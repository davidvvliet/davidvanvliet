import * as THREE from 'three';
import { STARS, SPECTRAL_COLORS, type StarSpec } from './solarSystemData';

// Fixed J2000 frame, matching the ecliptic frame used by the mission data.
// https://ssd.jpl.nasa.gov/horizons/manual.html (IAU76/80 fixed obliquity)
export const OBLIQUITY_DEG = 84381.448 / 3600;
const epsilon = THREE.MathUtils.degToRad(OBLIQUITY_DEG);
const cos = Math.cos(epsilon), sin = Math.sin(epsilon);

// Equatorial -> ecliptic -> scene (x, z, -y). North is (0, cos ε, -sin ε).
// This sky is inertial. The simulation date changes the planets and Earth's
// spin, not the catalogue epoch. No precession, parallax or proper motion.
export function skyDirection(raDeg: number, decDeg: number) {
  const ra = THREE.MathUtils.degToRad(raDeg);
  const dec = THREE.MathUtils.degToRad(decDeg);
  const y = Math.cos(dec) * Math.sin(ra);
  const z = Math.sin(dec);
  return new THREE.Vector3(Math.cos(dec) * Math.cos(ra), z * cos - y * sin, -y * cos - z * sin);
}

export type SkyStar = StarSpec & { direction: THREE.Vector3; px: number };
export function projectCatalogue(stars: StarSpec[]) {
  return stars.map(star => ({
    ...star,
    direction: skyDirection(star.raDeg, star.decDeg),
    px: Math.max(4, 22 * 10 ** (-.18 * star.magnitude)),
  }));
}

// Draws the star sprite texture once: core + halo + 4 main spikes + 4 fainter diagonals.
function makeStarTexture(): THREE.CanvasTexture {
  const size = 256;
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const ctx = c.getContext('2d')!;
  const mid = size / 2;
  ctx.clearRect(0, 0, size, size);
  ctx.globalCompositeOperation = 'lighter';

  const spike = (angle: number, length: number, width: number, alpha: number) => {
    ctx.save();
    ctx.translate(mid, mid);
    ctx.rotate(angle);
    const g = ctx.createLinearGradient(-length, 0, length, 0);
    g.addColorStop(0, 'rgba(255,255,255,0)');
    g.addColorStop(0.5, `rgba(255,255,255,${alpha})`);
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.fillRect(-length, -width / 2, length * 2, width);
    ctx.restore();
  };
  // Main cross, then a fainter diagonal cross (secondary struts).
  spike(0, mid, 2.2, 0.9);
  spike(Math.PI / 2, mid, 2.2, 0.9);
  spike(Math.PI / 4, mid * 0.55, 1.4, 0.35);
  spike(-Math.PI / 4, mid * 0.55, 1.4, 0.35);

  // Halo (wide, soft) and core (small, saturated).
  const halo = ctx.createRadialGradient(mid, mid, 0, mid, mid, mid * 0.5);
  halo.addColorStop(0, 'rgba(255,255,255,1)');
  halo.addColorStop(0.15, 'rgba(255,255,255,0.65)');
  halo.addColorStop(0.5, 'rgba(255,255,255,0.15)');
  halo.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = halo;
  ctx.fillRect(0, 0, size, size);
  const core = ctx.createRadialGradient(mid, mid, 0, mid, mid, mid * 0.09);
  core.addColorStop(0, 'rgba(255,255,255,1)');
  core.addColorStop(0.6, 'rgba(255,255,255,1)');
  core.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = core;
  ctx.fillRect(0, 0, size, size);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

// Billboard instances share a single indexed quad. Pixel offsets in clip space
// keep the core legible at the edges and at either simulation scale.
export function buildSky(radius: number, texture: THREE.Texture = makeStarTexture()) {
  const stars = projectCatalogue(STARS);
  const byName = new Map(stars.map(s => [s.name.toLowerCase(), s]));
  const geo = new THREE.InstancedBufferGeometry();
  const quad = new THREE.PlaneGeometry(1, 1);
  geo.setIndex(quad.index);
  geo.setAttribute('position', quad.attributes.position);
  geo.setAttribute('uv', quad.attributes.uv);
  geo.instanceCount = stars.length;
  const centres = new THREE.InstancedBufferAttribute(new Float32Array(stars.length * 4), 4);
  const colors = new THREE.InstancedBufferAttribute(new Float32Array(stars.length * 3), 3);
  const color = new THREE.Color();
  stars.forEach(({direction, px, spectral}, i) => {
    centres.setXYZW(i, direction.x * radius, direction.y * radius, direction.z * radius, px);
    color.setHex(SPECTRAL_COLORS[spectral]);
    colors.setXYZ(i, color.r, color.g, color.b);
  });
  geo.setAttribute('star', centres);
  geo.setAttribute('tint', colors);
  const scale = new THREE.Vector2();
  const material = new THREE.ShaderMaterial({
    uniforms: { glow: { value: texture }, pixel: { value: scale } },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      attribute vec4 star;
      attribute vec3 tint;
      uniform vec2 pixel;
      varying vec2 st;
      varying vec3 colour;
      void main() {
        st=uv;
        colour=tint;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(star.xyz,1.);
        gl_Position.xy+=position.xy*pixel*star.w*gl_Position.w;
        #include <logdepthbuf_vertex>
      }`,
    fragmentShader: `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      uniform sampler2D glow;
      varying vec3 colour;
      varying vec2 st;
      void main() {
        #include <logdepthbuf_fragment>
        gl_FragColor=texture2D(glow,st)*vec4(colour,1.);
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new THREE.Mesh(geo, material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 1;
  mesh.raycast = () => {}; // use screen-space nearest star instead
  const inv = new THREE.Quaternion();
  const projected = new THREE.Vector3();
  return {
    mesh, byName,
    resize(canvas: HTMLElement) {
      scale.set(2 / (canvas.clientWidth || 1), 2 / (canvas.clientHeight || 1));
    },
    pick(camera: THREE.PerspectiveCamera, canvas: HTMLElement, clientX: number, clientY: number, minimum: number) {
      if (!mesh.visible) return null;
      const rect = canvas.getBoundingClientRect();
      const x = clientX - rect.left;
      const y = clientY - rect.top;
      camera.getWorldQuaternion(inv).invert();
      let pick: SkyStar | null = null;
      let best = Infinity;
      for (const star of stars) {
        projected.copy(star.direction).applyQuaternion(inv);
        if (projected.z >= 0) continue;
        projected.applyMatrix4(camera.projectionMatrix);
        const dx = (projected.x + 1) * rect.width * .5 - x;
        const dy = (1 - projected.y) * rect.height * .5 - y;
        const distance = dx * dx + dy * dy;
        if (distance < best && distance <= Math.max(minimum, star.px * .35) ** 2) {
          best = distance;
          pick = star;
        }
      }
      return pick;
    },
    dispose() { geo.dispose(); material.dispose(); texture.dispose(); },
  };
}
