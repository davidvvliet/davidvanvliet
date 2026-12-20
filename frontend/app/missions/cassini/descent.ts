import * as THREE from "three";

// The final approach, well after jettison of the main chute and both halves of the entry shell.
// Distances in metres in the standalone Huygens GLB frame, +Y through the top platform.
// The canopy profile, light, terrain, drift and shot timing are illustrative.
const tau = Math.PI * 2;
const V = THREE.Vector3;
const smooth = THREE.MathUtils.smoothstep;
const mix = THREE.MathUtils.lerp;
const haze = 0xe19c59;

function hash(x: number, y: number) {
  let n = Math.imul(x, 374761393) + Math.imul(y, 668265263);
  n = Math.imul(n ^ (n >>> 13), 1274126177);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
}

function noise(x: number, z: number, period = 65536) {
  const a = Math.floor(x), b = Math.floor(z);
  const u = smooth(x - a, 0, 1), v = smooth(z - b, 0, 1);
  const at = (i: number, j: number) => hash(i & (period - 1), j & (period - 1));
  return mix(mix(at(a, b), at(a + 1, b), u), mix(at(a, b + 1), at(a + 1, b + 1), u), v);
}

// Small, locally generated maps. No network requests or dependency on the renderer's tone mapping.
function texture(width: number, height: number, paint: (u: number, v: number) => number[]) {
  const pixels = new Uint8Array(width * height * 4);
  for (let j = 0; j < height; ++j) {
    for (let i = 0; i < width; ++i) {
      const rgba = paint((i + 0.5) / width, (j + 0.5) / height);
      const offset = 4 * (j * width + i);
      for (let k = 0; k < 4; ++k) pixels[offset + k] = THREE.MathUtils.clamp(rgba[k] ?? 255, 0, 255);
    }
  }
  const map = new THREE.DataTexture(pixels, width, height);
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipMapLinearFilter;
  map.generateMipmaps = true;
  map.needsUpdate = true;
  return map;
}

// A broad patch of diffused sunlight instead of a hard solar disc. The horizon fades to the
// same colour as the distant terrain. Its darker lower hemisphere reflects in the metal.
function atmosphere() {
  const map = texture(512, 256, (u, v) => {
    const elevation = Math.PI * (v - 0.5);
    const azimuth = tau * (u - 0.5);
    const h = Math.sin(elevation);
    const dist = 1 - (Math.cos(azimuth + 1.04) * Math.cos(elevation) * 0.984 + h * 0.178);
    const glow = (Math.exp(-4 * dist) + 0.73 * Math.exp(-26 * dist)) * smooth(h, -0.16, 0.07);
    const high = Math.pow(Math.max(0, h), 0.68);
    const ground = smooth(-h, 0.21, 0.41);
    const veil = 0.6 * noise(u * 8, v * 42, 8) + 0.28 * noise(u * 32, v * 105, 32)
      + 0.12 * noise(u * 128, v * 256, 128);
    const m = (veil - 0.5) * 30 * smooth(h, 0, 0.08) + (hash(u * 512, v * 256) - 0.5) * 3;
    return [
      225 - 132 * high + 70 * glow - 164 * ground + m,
      156 - 120 * high + 63 * glow - 128 * ground + m,
      89 - 67 * high + 55 * glow - 73 * ground + m,
    ];
  });
  map.mapping = THREE.EquirectangularReflectionMapping;
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

// The DISR images show rounded ice cobbles and darker channels between bright uplands.
// https://nssdc.gsfc.nasa.gov/planetary/titan_images.html
function bank(x: number, z: number) {
  const meander = x + 7 * Math.sin(z * 0.074) + 2.4 * Math.sin(z * 0.23 + x * 0.17);
  const fork = 0.57 * z + x * 0.5 + 3 * Math.sin(x * 0.16) - 8;
  return smooth(Math.min(Math.abs(meander), Math.abs(fork) * 2.6) + noise(x / 4, z / 4) * 2 + noise(x, z), 3.3, 9.7);
}

function level(x: number, z: number) {
  const r = Math.hypot(x, z);
  const terraces = bank(x, z) * (1.25 + noise(x / 18, z / 18) * 4);
  const relief = 0.69 * noise(x / 3, z / 3) + 0.12 * noise(x, z) + 0.08 * noise(x * 4, z * 4);
  return (terraces + relief) * smooth(r, 5, 34) + smooth(r, 28, 140) * 15 * noise(x / 39, z / 39)
    + smooth(r, 0.7, 6) * 0.035 * noise(x * 3, z * 3);
}

function floodplain(scene: THREE.Scene, shadow: THREE.Texture) {
  // Concentrate vertices under the approach, where the lens skims over the stones.
  const half = 78, stride = 2 * half + 1;
  const coordinate = (i: number) => 0.063 * i + 315 * Math.sign(i) * Math.pow(Math.abs(i) / half, 4);
  const floor = new THREE.PlaneGeometry(1, 1, 2 * half, 2 * half);
  const { position, uv } = floor.attributes;
  const color = new THREE.Color(), mud = new THREE.Color(0x60311c), shore = new THREE.Color(0xd69a66);
  const colors = new THREE.BufferAttribute(new Float32Array(position.count * 3), 3);
  for (let i = 0; i < position.count; ++i) {
    const x = coordinate(i % stride - half), z = coordinate(Math.floor(i / stride) - half);
    position.setXYZ(i, x, level(x, z), z);
    uv.setXY(i, x / 4.67, z / 4.67);
    const sand = 0.58 * bank(x, z) + 0.18 * noise(x * 0.48, z * 0.48) + 0.16 * noise(x * 2, z * 2)
      + 0.12 * noise(x * 8, z * 8);
    color.lerpColors(mud, shore, sand);
    colors.setXYZ(i, color.r, color.g, color.b);
  }
  floor.setAttribute("color", colors);
  floor.computeVertexNormals();
  const grains = texture(256, 256, (u, v) => {
    const g = 106 + 67 * hash(256 * u, 256 * v) + 54 * noise(32 * u, 32 * v, 32) + 30 * noise(128 * u, 128 * v, 128);
    return [g, g, g];
  });
  grains.wrapS = grains.wrapT = THREE.RepeatWrapping;
  scene.add(new THREE.Mesh(floor, new THREE.MeshLambertMaterial({ map: grains, vertexColors: true })));

  // The irregular profile, embedded bases and contact shade keep the field legible
  // at eye level. Colour in object space darkens the bottom of each stone.
  const pebble = new THREE.IcosahedronGeometry(1, 1);
  const vertices = pebble.attributes.position;
  const tones = new THREE.BufferAttribute(new Float32Array(vertices.count * 3), 3);
  for (let i = 0; i < vertices.count; i++) {
    const x = vertices.getX(i), y = vertices.getY(i), z = vertices.getZ(i);
    const k = 0.89 + 0.21 * noise(x * 1.7 + z, z * 2.7 + y);
    vertices.setXYZ(i, x * k, y * k, z * k);
    const lift = 0.26 + 0.74 * smooth(y, -0.27, 0.8);
    tones.setXYZ(i, lift, lift, lift);
  }
  pebble.setAttribute("color", tones);
  // Interpolate the rendered triangles, rather than resampling the continuous height
  // function. The coarser grid on distant slopes would otherwise leave stones in the air.
  const coords = Array.from({length: stride}, (_, i) => coordinate(i - half));
  const interval = (x: number) => coords.findIndex(c => c > x) - 1;
  const normal = new V(), face = new V(0, 0, 1);
  function surface(x: number, z: number) {
    const i = interval(x), j = interval(z);
    const dx = coords[i + 1] - coords[i], dz = coords[j + 1] - coords[j];
    const u = (x - coords[i]) / dx, v = (z - coords[j]) / dz;
    const k = i + j * stride;
    const a = position.getY(k), b = position.getY(k + 1);
    const c = position.getY(k + stride), d = position.getY(k + stride + 1);
    if (u + v <= 1) {
      normal.set((a - b) / dx, 1, (a - c) / dz).normalize();
      return a + u * (b - a) + v * (c - a);
    }
    normal.set((c - d) / dx, 1, (b - d) / dz).normalize();
    return d + (1 - u) * (c - d) + (1 - v) * (b - d);
  }
  const count = 740;
  const stones = new THREE.InstancedMesh(pebble, new THREE.MeshLambertMaterial({ vertexColors: true, map: grains }), count);
  const shadows = new THREE.InstancedMesh(new THREE.PlaneGeometry(), new THREE.MeshBasicMaterial({
    map: shadow, color: 0x240e08, transparent: true, opacity: 0.79, depthWrite: false,
  }), count);
  const transform = new THREE.Object3D();
  for (let i = 0; i < count; i++) {
    const a = tau * hash(i, 11), d = 0.12 + 19 * Math.pow(hash(i, 18), 1.31);
    const x = d * Math.cos(a), z = d * Math.sin(a), y = surface(x, z);
    const r = 0.013 + 0.1 * Math.pow(hash(i, 2), 2.1) * smooth(d, 0.32, 0.78);
    transform.scale.set(r, r * (0.32 + 0.46 * hash(i, 5)), r * (0.43 + 0.49 * hash(i, 3)));
    transform.rotation.set(0.32 * hash(i, 10), a * 4, hash(i, 6) * 0.39 - 0.2);
    transform.position.set(x, y + 0.14 * r, z);
    transform.updateMatrix();
    stones.setMatrixAt(i, transform.matrix);
    stones.setColorAt(i, color.lerpColors(mud, shore, 0.26 + 0.74 * hash(i, 9)).multiplyScalar(1.67));
    transform.quaternion.setFromUnitVectors(face, normal);
    transform.scale.set(4.2 * r, 3.6 * r, 1);
    transform.position.set(x, y, z).addScaledVector(normal, 0.003);
    transform.updateMatrix();
    shadows.setMatrixAt(i, transform.matrix);
  }
  scene.add(stones, shadows);
  return grains;
}

// Stabiliser disk-gap-band, nominal diameter 3.03 m. Not the discarded 8.30 m main.
// https://www.esa.int/esapub/sp/sp1278/sp1278web_extract.pdf#page=24
// Bridle confluence station in the probe frame, from NASA's entry/descent model.
// https://ntrs.nasa.gov/api/citations/20240015700/downloads/Pensado_HuygensSciTech2025.pdf#page=8
const swivelHeight = 4.268;
const gores = 16;

function fabric() {
  // Each row gives inflated radius, height above swivel, billow depth and reinforcement.
  // Separate strips leave the apex vent and the annular slot genuinely open.
  const disk = [
    [0.104, 3.96, 0.003, 0.48], [0.13, 3.958, 0.007, 0.7], [0.14, 3.957, 0.01, 1],
    [0.37, 3.931, 0.023, 1], [0.65, 3.845, 0.041, 1], [0.86, 3.73, 0.054, 1],
    [1.026, 3.576, 0.061, 1], [1.145, 3.408, 0.052, 1], [1.186, 3.32, 0.04, 1],
    [1.189, 3.31, 0.037, 0.5], [1.194, 3.29, 0.029, 0.5],
  ];
  const band = [
    [1.195, 3.102, 0.029, 0.5], [1.196, 3.078, 0.029, 0.5], [1.196, 3.07, 0.03, 1],
    [1.191, 2.98, 0.051, 1], [1.16, 2.84, 0.048, 1], [1.116, 2.712, 0.028, 1],
    [1.113, 2.704, 0.024, 0.54], [1.103, 2.68, 0.013, 0.54],
  ];
  const pos: number[] = [], colors: number[] = [], faces: number[] = [];
  const stitch = [0, 0.025, 0.048, 0.16, 0.31, 0.5, 0.69, 0.84, 0.952, 0.975, 1];
  const shade = new THREE.Color();
  for (const rows of [disk, band]) {
    for (let i = 0; i < gores; i++) {
      rows.forEach(([r, y, depth, strength], j) => {
        stitch.forEach((u, k) => {
          const a = tau * (i + u) / gores;
          const fullness = depth * Math.pow(Math.sin(u * Math.PI), 0.78);
          const radius = r + fullness * r / 1.2;
          const tilt = rows === band ? 0.06 : 1 - Math.pow(r / 1.2, 2);
          const s = pos.length / 3;
          pos.push(radius * Math.cos(a), y + tilt * fullness, radius * Math.sin(a));
          shade.setHex(rows === band ? 0xcb8051 : 0xf8e6c8);
          const seam = u < 0.04 || u > 0.96;
          shade.multiplyScalar(strength * (seam ? 0.39 : 0.93 + hash(i, 11) * 0.07));
          colors.push(shade.r, shade.g, shade.b);
          if (j && k) {
            const p = s - stitch.length;
            faces.push(p - 1, p, s, p - 1, s, s - 1);
          }
        });
      });
    }
  }
  const cloth = new THREE.BufferGeometry();
  cloth.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  cloth.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  cloth.setIndex(faces);
  cloth.computeVertexNormals();
  return new THREE.Mesh(cloth, new THREE.MeshLambertMaterial({
    vertexColors: true, side: THREE.DoubleSide, emissive: 0x673218,
  }));
}

// Suspension lines use physical cylinders so the near bridle reads in silhouette and highlights.
// The three ropes below the swivel follow the spinning module. Those above turn with the skirt.
function lines(segments: [THREE.Vector3, THREE.Vector3, number][]) {
  const instance = new THREE.InstancedMesh(
    new THREE.CylinderGeometry(1, 1, 1, 6), new THREE.MeshLambertMaterial({ color: 0x79442b }), segments.length,
  );
  const m = new THREE.Object3D(), up = new V(0, 1, 0);
  segments.forEach(([a, b, radius], i) => {
    m.position.lerpVectors(a, b, 0.5);
    m.scale.set(radius, a.distanceTo(b), radius);
    m.quaternion.setFromUnitVectors(up, b.clone().sub(a).normalize());
    m.updateMatrix();
    instance.setMatrixAt(i, m.matrix);
  });
  return instance;
}

function parachute(probe: THREE.Object3D) {
  const swivel = new THREE.Group();
  const chute = new THREE.Group();
  const module = new THREE.Group();
  const link = new THREE.Mesh(
    new THREE.CylinderGeometry(0.046, 0.054, 0.18, 10),
    new THREE.MeshStandardMaterial({ color: 0xac8867, roughness: 0.4, metalness: 0.74 }),
  );
  swivel.add(link, chute, module);
  probe.traverse(o => {
    if (o.userData.assembly === "front_shield" || o.userData.assembly === "back_cover" || o.name === "parachute_lid") {
      o.visible = false;
    }
  });
  // Start at the actual parachute jettison fixtures on the top deck.
  const bridles: Parameters<typeof lines>[0] = [];
  for (const name of ["pjm_1_bar", "pjm_2_bar", "pjm_3_bar"]) {
    const bar = probe.getObjectByName(name);
    if (bar) bridles.push([bar.position, new V(0, swivelHeight, 0), 0.011]);
  }
  const harness = new THREE.Group();
  harness.add(probe, lines(bridles));
  // The GLB models the closed launch package. Give its now-empty canister a recessed
  // opening in the same local frame as parachute_container (spec units_top_platform).
  const canister = probe.getObjectByName("parachute_container");
  if (canister) {
    const well = new THREE.Group();
    const dark = new THREE.MeshLambertMaterial({ color: 0x281c17 });
    const casing = new THREE.MeshStandardMaterial({ color: 0xc1ac86, roughness: 0.64, metalness: 0.27 });
    const panel = (x: number, y: number, z: number, w: number, h: number, depth: number, paint: THREE.Material) => {
      const wall = new THREE.Mesh(new THREE.BoxGeometry(w, h, depth), paint);
      wall.position.set(x, y, z);
      well.add(wall);
    };
    panel(0, -0.07, 0, 0.4, 0.015, 0.232, dark);
    for (const side of [-1, 1]) {
      panel(0, 0, side * 0.11, 0.4, 0.155, 0.012, casing);
      panel(side * 0.194, 0, 0, 0.012, 0.155, 0.208, casing);
      for (const x of [-0.122, 0.122]) panel(x, 0, side * 0.118, 0.014, 0.148, 0.006, dark);
    }
    canister.visible = false;
    well.position.copy(canister.position);
    well.quaternion.copy(canister.quaternion);
    harness.add(well);
  }
  harness.position.y = -swivelHeight;
  module.add(harness);
  const rig: Parameters<typeof lines>[0] = [];
  for (let i = 0; i < gores; ++i) {
    const a = tau * i / gores;
    const point = (r: number, y: number) => new V(Math.cos(a) * r, y, Math.sin(a) * r);
    rig.push([new V(0, 0.066, 0), point(1.103, 2.68), 0.006],
      [point(1.195, 3.102), point(1.194, 3.29), 0.008]);
  }
  chute.add(fabric(), lines(rig));
  return { swivel, chute, module };
}

export function createDescent(probe: THREE.Object3D) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.025, 485);
  const sky = atmosphere();
  scene.background = scene.environment = sky;
  scene.environmentIntensity = 0.87;
  scene.fog = new THREE.FogExp2(haze, 0.0088);
  const sunlight = new THREE.DirectionalLight(0xffe4b5, 2.24);
  sunlight.position.set(0.52, 0.64, -0.85);
  const rim = new THREE.DirectionalLight(0xffb56e, 1.54);
  rim.position.set(-0.9, 0.27, 0.5);
  scene.add(sunlight, rim, new THREE.HemisphereLight(0xffe5c7, 0xb86842, 1.25));

  const soft = texture(64, 64, (u, v) => {
    const d = Math.hypot(2 * u - 1, 2 * v - 1);
    return [255, 255, 255, 255 * (1 - smooth(d, 0.12, 1))];
  });
  const grains = floodplain(scene, soft);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(), new THREE.MeshBasicMaterial({
    map: soft, transparent: true, color: 0x1b0904, depthWrite: false,
  }));
  shadow.rotation.x = -Math.PI / 2;
  const { swivel, module, chute } = parachute(probe);
  scene.add(swivel, shadow);
  const offset = new V(), aim = new V(), right = new V();

  function update(t: number, aspect: number) {
    const p = THREE.MathUtils.clamp(t, 0, 1);
    const seconds = p * 13;
    const remaining = 1 - p;
    // Pull time out of the last few metres for the hand-off to the actual DISR image.
    const altitude = 0.304 + 59 * Math.pow(remaining, 1.5);
    const sway = 0.16 + 0.84 * smooth(altitude, 0.3, 6);
    swivel.position.set(remaining * 4.8 + 0.45 * Math.sin(tau * p), altitude + swivelHeight, remaining * 2);
    // The probe reversed its spin a few minutes into descent, well before this shot.
    // https://www.esa.int/Science_Exploration/Space_Science/Cassini-Huygens/Huygens_landing_spin_mystery_solved
    module.rotation.set(sway * 0.053 * Math.sin(1.7 * seconds), 1.2 - 0.24 * seconds,
      sway * 0.067 * Math.cos(1.42 * seconds), "ZXY");
    chute.rotation.set(0.042 * Math.sin(1.7 * seconds - 0.74), 0.046 * seconds, 0.065 * Math.cos(1.42 * seconds - 0.64));
    const breath = 1 + 0.009 * Math.sin(3.7 * seconds) + 0.004 * Math.sin(5.9 * seconds);
    chute.scale.set(breath, 1, breath);

    offset.set(0, -swivelHeight, 0).applyEuler(module.rotation).add(swivel.position);
    shadow.position.set(offset.x - altitude * 0.22, 0.006, offset.z + altitude * 0.31);
    shadow.scale.setScalar(1.85 + 0.94 * altitude);
    shadow.material.opacity = 0.8 / (1 + 0.54 * altitude);

    // Keep both ends of the rig clear of the captions in the wide shot, then move down
    // beside the spinning deck and let the canopy pass out of frame overhead.
    const close = smooth(p, 0.34, 0.86);
    const arrival = smooth(p, 0.74, 1);
    const height = mix(12.8 - 0.68 * Math.sin(p * Math.PI), Math.max(2.06, 2.64 / aspect), close);
    const radius = height / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov * 0.5)));
    const azimuth = -0.24 + 1.22 * smooth(p, 0, 1);
    const elevation = -0.12 + 0.71 * smooth(p, 0, 0.61) - 0.555 * arrival;
    right.set(Math.cos(azimuth), 0, -Math.sin(azimuth));
    aim.lerpVectors(swivel.position, offset, close);
    aim.y = altitude + mix(3.86, 0.145, close);
    camera.position.set(Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), Math.cos(azimuth) * Math.cos(elevation));
    camera.position.multiplyScalar(radius).add(aim);
    aim.addScaledVector(right, (1 - close) * 0.105 * height * Math.min(1, aspect));
    camera.lookAt(aim);
    if (aspect !== camera.aspect) {
      camera.aspect = aspect;
      camera.updateProjectionMatrix();
    }
  }

  function dispose() {
    // The mission owns the loaded probe, including its material and texture lifetimes.
    probe.removeFromParent();
    const materials = new Set<THREE.Material>();
    scene.traverse(o => {
      if (o instanceof THREE.Mesh) {
        o.geometry.dispose();
        materials.add(o.material);
        if (o instanceof THREE.InstancedMesh) o.dispose();
      }
    });
    materials.forEach(m => m.dispose());
    sky.dispose();
    grains.dispose();
    soft.dispose();
    scene.clear();
  }

  update(0, 1);
  return { scene, camera, update, dispose };
}
