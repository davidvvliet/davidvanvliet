import * as THREE from 'three';

// Illustrative local terrain. The model's axes are metres, Y up, with the pad bottoms at zero.
// No atmosphere to hide the far field. Keep a continuous mesh from the pads to the horizon.
export function random(x: number, z: number) {
  const n = Math.imul(x, 374761393) + Math.imul(z, 668265263);
  const m = Math.imul(n ^ (n >>> 13), 1274126177);
  return ((m ^ (m >>> 16)) >>> 0) / 4294967296;
}

const mix = THREE.MathUtils.lerp;
const ease = THREE.MathUtils.smoothstep;
const tau = 2 * Math.PI;

function noise(x: number, z: number, period = 65536) {
  const i = Math.floor(x), j = Math.floor(z);
  const u = ease(x - i, 0, 1), v = ease(z - j, 0, 1);
  const at = (a: number, b: number) => random(a & (period - 1), b & (period - 1));
  return mix(mix(at(i, j), at(i + 1, j), u), mix(at(i, j + 1), at(i + 1, j + 1), u), v);
}

function soil() {
  // Repeating fine grains over non-repeating, vertex-coloured ejecta.
  const side = 256;
  const pixels = new Uint8Array(side * side * 4);
  for (let y = 0; y < side; y++) {
    for (let x = 0; x < side; x++) {
      const u = x / side, v = y / side;
      const n = 101 + 68 * random(x, y) + 46 * noise(u * 64, v * 64, 64) + 40 * noise(u * 16, v * 16, 16);
      const p = 4 * (y * side + x);
      pixels[p] = pixels[p + 1] = pixels[p + 2] = n;
      pixels[p + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(pixels, side, side);
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.generateMipmaps = true;
  map.anisotropy = 4;
  map.needsUpdate = true;
  return map;
}

function craters() {
  const bowls = [[16, -18, 8], [-31, -12, 12], [-53, -99, 46], [65, 28, 19], [95, -60, 29]];
  for (let i = 0; i < 126; i++) {
    if (i < 33) {
      const x = 290 * random(i, 10) - 130, z = -50 - 200 * random(i, 11);
      bowls.push([x, z, 5 + 19 * random(i, 14)]);
    }
    const angle = tau * random(i, 88);
    const radius = 5.8 + Math.pow(random(i, 53), 2) * 86;
    const size = 0.29 + (radius * 0.095 + 0.53) * random(i, 15);
    bowls.push([radius * Math.cos(angle), radius * Math.sin(angle), size]);
  }
  return bowls;
}

function moonFloor() {
  // Concentric rings avoid the needle-like triangles of a rectangular grid
  // stretched towards the horizon. Weld the seam by wrapping the indices.
  const rings = 143, stride = 286;
  const grid = Array.from({length: rings + 1}, (_, i) => {
    const t = i / rings;
    return 0.106 * i + 30 * t ** 3 + 175 * t ** 6 + 430 * t ** 11;
  });
  const floor = new THREE.BufferGeometry();
  const vertices = (rings + 1) * stride;
  floor.setAttribute('position', new THREE.BufferAttribute(new Float32Array(vertices * 3), 3));
  floor.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(vertices * 2), 2));
  const faces = [];
  for (let i = 0; i < stride * rings; i++) {
    const next = i + 1 - ((i + 1) % stride === 0 ? stride : 0);
    faces.push(i, i + stride, next, next, i + stride, next + stride);
  }
  floor.setIndex(faces);
  const {position, uv} = floor.attributes;
  const tones = new THREE.BufferAttribute(new Float32Array(position.count * 3), 3);
  const bowls = craters();
  for (let i = 0; i < position.count; i++) {
    const angle = tau * (i % stride) / stride;
    const r = grid[Math.floor(i / stride)];
    const x = Math.sin(angle) * r, z = Math.cos(angle) * r;
    const small = (noise(x * 1.6, z * 1.6) - 0.5) * (1 - ease(r, 7, 32));
    const detail = noise(x * 4, z * 4) - 0.5;
    const region = noise(x * 0.08, z * 0.08) - 0.5;
    let y = 0.024 * small + 0.012 * detail + (noise(x * 0.36, z * 0.36) - 0.5) * 0.11;
    y += ease(r, 5, 30) * region * 1.07 + ease(r, 22, 92) * (noise(x / 48, z / 48) - 0.5) * 4.7;
    y += ease(r, 70, 420) * (noise(x / 107, z / 107) - 0.37) * 17;
    let light = 0.60 + region * 0.33 + small * 0.19 + detail * 0.12;
    for (let k = 0; k < bowls.length; ++k) {
      const [cx, cz, size] = bowls[k];
      if (Math.abs(x - cx) > 1.8 * size || Math.abs(z - cz) > 1.8 * size) continue;
      const d2 = ((x - cx) ** 2 + (z - cz) ** 2) / (size * size);
      if (d2 >= 3.24) continue;
      const d = Math.sqrt(d2) * (1 + 0.054 * small + 0.085 * region);
      const rim = Math.exp(-((d - 1) ** 2) * 29);
      const pit = 1 - ease(d, 0.09, 1);
      y += size * (0.069 * rim - 0.243 * pit);
      light += rim * 0.13 - pit * 0.15;
    }
    // The four rigid landing pads must share their contact plane. Preserve relief between them.
    const pad = Math.hypot(Math.max(Math.abs(x), Math.abs(z)) - 4.256, Math.min(Math.abs(x), Math.abs(z)));
    y *= ease(pad, 0.63, 1.35);
    position.setXYZ(i, x, y, z);
    uv.setXY(i, x / 4.3, z / 4.3);
    tones.setXYZ(i, light * 1.02, light, light * 0.96);
  }
  floor.setAttribute('color', tones);
  floor.computeVertexNormals();

  // Place stones exactly on the coarse triangles too, even across a crater rim.
  const cell = (x: number) => grid.findIndex(bound => bound > x) - 1;
  function sample(x: number, z: number) {
    const r = Math.hypot(x, z), angle = THREE.MathUtils.euclideanModulo(Math.atan2(x, z) / tau, 1) * stride;
    const i = Math.floor(angle), j = cell(r), k = i + stride * j, next = (i + 1) % stride + stride * j;
    const u = angle - i, v = (r - grid[j]) / (grid[j + 1] - grid[j]);
    const a = position.getY(k), b = position.getY(next), c = position.getY(k + stride), d = position.getY(next + stride);
    return u + v <= 1 ? a + u * (b - a) + v * (c - a) : d + (1 - u) * (c - d) + (1 - v) * (b - d);
  }
  return { floor, sample };
}

export function tranquility() {
  const landscape = new THREE.Group();
  const { floor, sample } = moonFloor();
  const finish = new THREE.MeshLambertMaterial({ map: soil(), vertexColors: true });
  const ground = new THREE.Mesh(floor, finish);
  ground.receiveShadow = true;

  const stone = new THREE.IcosahedronGeometry(1);
  const pos = stone.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const k = 0.73 + 0.49 * noise(x * 2.1 + z, z * 2.8 + y);
    pos.setXYZ(i, x * k, Math.min(0.62, y) * k, z * k);
  }
  stone.computeVertexNormals();
  const rocks = new THREE.InstancedMesh(stone, new THREE.MeshLambertMaterial({ map: finish.map }), 1270);
  const transform = new THREE.Object3D();
  const tint = new THREE.Color();
  let count = 0;
  for (let i = 0; i < rocks.count; i++) {
    const angle = tau * random(i, 23);
    const distance = 1.3 + 62 * Math.pow(random(i, 75), 1.92);
    const x = distance * Math.cos(angle), z = distance * Math.sin(angle);
    const radius = 0.015 + (0.10 + 0.22 * ease(distance, 6, 28)) * random(i, 83) ** 3;
    if (Math.hypot(Math.max(Math.abs(x), Math.abs(z)) - 4.256, Math.min(Math.abs(x), Math.abs(z))) < 0.68 + radius) continue;
    transform.position.set(x, sample(x, z), z);
    transform.rotation.set(0.4 * random(i, 41), 3 * angle, 0.58 * random(i, 91));
    transform.scale.set(radius, radius * (0.53 + 0.55 * random(i, 14)), radius * (0.46 + 0.58 * random(i, 29)));
    transform.updateMatrix();
    rocks.setMatrixAt(count, transform.matrix);
    rocks.setColorAt(count++, tint.setHex(0xdbd7ce).multiplyScalar(0.32 + random(i, 13) * 0.7));
  }
  rocks.count = count;
  rocks.castShadow = rocks.receiveShadow = true;
  landscape.add(ground, rocks);
  return landscape;
}
