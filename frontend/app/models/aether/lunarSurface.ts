import * as THREE from "three";

const CAP = Math.PI / 12;
const SEG = 256;

/** The Moon's colour and normal maps are in NASA SVS CGI Moon Kit coordinates.
 * https://svs.gsfc.nasa.gov/4720/ — LROC albedo and normals derived from LOLA.
 * The large pair costs 255 MiB on the GPU including mipmaps. Narrow windows
 * still use full resolution. The smaller pair needs 53 MiB. */
export function moonMapSize(maxTexture: number, memoryGB: number | undefined, touchOnly: boolean) {
  if (maxTexture < 4096 || (memoryGB ?? Infinity) <= 2) return 2048;
  if (maxTexture < 8192 || (memoryGB ?? Infinity) <= 4 || touchOnly) return 4096;
  return 8192;
}

// Use the same longitude samples at the shared edges. Every region can read
// the original globe at UV0, even if neither of its polar files is available.
// UV1 is a polar stereographic projection with image x along body +X, up along +Y.
function region(radius: number, start: number, end: number, rows: number, polar: boolean) {
  const count = (rows + 1) * (SEG + 1);
  const position = new Float32Array(3 * count), normal = new Float32Array(3 * count);
  const uv = new Float32Array(2 * count);
  const cap = polar ? new Float32Array(2 * count) : null;
  const indices = new Uint16Array(rows * SEG * 6);
  for (let i = 0; i <= rows; i++) {
    const colat = i === rows ? end : start + (end - start) * i / rows;
    const radial = colat === Math.PI ? 0 : Math.sin(colat), z = Math.cos(colat);
    const q = 0.5 * Math.tan(Math.min(CAP, colat, Math.PI - colat) / 2) / Math.tan(CAP / 2);
    for (let j = 0; j <= SEG; j++) {
      const k = i * (SEG + 1) + j;
      const lon = 2 * Math.PI * (j / SEG) - Math.PI;
      const c = Math.cos(lon), s = j === 0 || j === SEG ? 0 : Math.sin(lon);
      const x = radial * c, y = radial * s;
      position[3 * k] = radius * x; position[3 * k + 1] = radius * z; position[3 * k + 2] = -radius * y;
      normal[3 * k] = x; normal[3 * k + 1] = z; normal[3 * k + 2] = -y;
      uv[2 * k] = j / SEG; uv[2 * k + 1] = 1 - colat / Math.PI;
      if (cap) { cap[2 * k] = 0.5 + q * c; cap[2 * k + 1] = 0.5 + q * s; }
      if (i === rows || j === SEG) continue;
      const b = k + SEG + 1;
      indices.set([k, b, k + 1, b, b + 1, k + 1], (i * SEG + j) * 6);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(position, 3));
  g.setAttribute("normal", new THREE.BufferAttribute(normal, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  if (cap) g.setAttribute("uv1", new THREE.BufferAttribute(cap, 2));
  g.setIndex(new THREE.BufferAttribute(indices, 1));
  return g;
}

// At low altitude one global map texel can span dozens of screen pixels.
// Continue the launch site's procedural regolith grain over that interval,
// using Moon-fixed coordinates so it stays put across the polar seams.
// Only the supplied albedo and normal maps describe actual geographic features.
function nearSurface(material: THREE.MeshStandardMaterial, grain: THREE.Texture) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.regolith = { value: grain };
    shader.vertexShader = "varying vec3 lunarNormal, rake;\n" + shader.vertexShader.replace("#include <begin_vertex>", `
      #include <begin_vertex>
      lunarNormal = normal;
      rake = normalize(normalMatrix * vec3(.8, 0., .6));
    `);
    shader.fragmentShader = "varying vec3 lunarNormal, rake; uniform sampler2D regolith;\n" +
      shader.fragmentShader.replace("#include <map_fragment>", `
        #include <map_fragment>
        vec3 n = normalize(lunarNormal);
        vec3 w = n*n;
        w *= w;
        w /= dot(w, vec3(1.));
        // World units are metres at draw time. At the horizon and from high
        // orbit, fade to the surveyed relief alone.
        float closeUp = 1. - smoothstep(105000., 480000., length(vViewPosition));
        vec3 uvw = n * 137.;
        vec3 grain = vec3(texture2D(regolith,uvw.yz).r,
                          texture2D(regolith,uvw.zx).r,
                          texture2D(regolith,uvw.xy).r);
        float detail = clamp((dot(grain,w) - .615) * 3.4, -.56, .60);
        diffuseColor.rgb *= 1. + detail * closeUp;
      `).replace("#include <normal_fragment_maps>", `
        #include <normal_fragment_maps>
        // Low, Moon-fixed fill to read real slopes in the shadow of the pole.
        float relief = dot(normal - nonPerturbedNormal, rake);
        totalEmissiveRadiance += clamp(.036 + relief * .21, .004, .109)
                               * diffuseColor.rgb * closeUp;
      `);
  };
}

/** Borrow the shared Moon and its 2K map for the pad. Request each region
 * and texture independently once the flight starts. */
export function launchMoon(moon: THREE.Mesh, radius: number, size: number, anisotropy: number, grain?: THREE.Texture) {
  const original = { geometry: moon.geometry, material: moon.material };
  const globe = new THREE.MeshStandardMaterial({ map: (moon.material as THREE.MeshBasicMaterial).map });
  moon.material = globe;
  moon.geometry = new THREE.SphereGeometry(radius, SEG, 128);

  const stop = new AbortController();
  const maps: THREE.Texture[] = [];
  const caps: THREE.Mesh<THREE.BufferGeometry, THREE.MeshStandardMaterial>[] = [];

  // A stalled normal must never delay its colour or a different region.
  async function load(name: string, target: THREE.MeshStandardMaterial,
    slot: "map" | "normalMap", priority: RequestPriority, fallback?: string) {
    const polar = target !== globe;
    try {
      const response = await fetch(`/models/aether-launch/${name}.jpg`, { signal: stop.signal, priority });
      if (!response.ok) throw new Error(name);
      const bitmap = await createImageBitmap(await response.blob(), { imageOrientation: "flipY", colorSpaceConversion: "none" });
      if (stop.signal.aborted) { bitmap.close(); return; }
      const texture = new THREE.Texture(bitmap);
      texture.anisotropy = anisotropy;
      if (slot === "map") texture.colorSpace = THREE.SRGBColorSpace;
      if (polar) texture.channel = 1;
      texture.needsUpdate = true;
      maps.push(texture);
      const previous = target[slot];
      target[slot] = texture;
      target.needsUpdate = true;
      if (!polar) {
        for (const cap of caps) {
          // Keep any polar detail that beat the wider image to the screen.
          if (cap.material[slot] !== previous) continue;
          cap.material[slot] = texture;
          cap.material.needsUpdate = true;
        }
      }
    } catch {
      // Retain the currently visible map if an optional upgrade is unavailable.
      if (fallback && !stop.signal.aborted) void load(fallback, target, slot, priority);
    }
  }

  return {
    start() {
      if (caps.length || stop.signal.aborted) return;
      // Install a complete globe in one step before any download finishes.
      const south = new THREE.Mesh(region(radius, Math.PI - CAP, Math.PI, 40, true), globe.clone());
      const north = new THREE.Mesh(region(radius, 0, CAP, 40, true), globe.clone());
      const band = region(radius, CAP, Math.PI - CAP, 107, false);
      if (grain) {
        for (const mat of [globe, south.material, north.material]) nearSurface(mat, grain);
        globe.needsUpdate = true;
      }
      moon.geometry.dispose();
      moon.geometry = band;
      caps.push(south, north);
      moon.add(south, north);
      // Launch is near the south pole. Both of its maps together are ~360 KiB.
      void load("moon-cap-s", south.material, "map", "high");
      void load("moon-cap-s-normal", south.material, "normalMap", "high");
      void load("moon-cap-n", north.material, "map", "auto");
      void load("moon-cap-n-normal", north.material, "normalMap", "auto");
      if (size === 8192) {
        void load("moon-8k", globe, "map", "low", "moon-4k");
        void load("moon-normal", globe, "normalMap", "low", "moon-normal-2k");
      } else {
        if (size === 4096) void load("moon-4k", globe, "map", "low");
        void load("moon-normal-2k", globe, "normalMap", "low");
      }
    },
    dispose() {
      if (stop.signal.aborted) return;
      stop.abort();
      for (const cap of caps) {
        moon.remove(cap);
        cap.geometry.dispose();
        cap.material.dispose();
      }
      moon.geometry.dispose();
      globe.dispose();
      for (const map of maps) {
        map.dispose();
        map.image.close();
      }
      Object.assign(moon, original);
    },
  };
}
