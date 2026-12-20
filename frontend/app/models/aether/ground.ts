import * as THREE from "three";

// The launch site: the real terrain around the track (scripts/aether/terrain.py), rebuilt here on the
// curved Moon. Two frames are used:
//  - launch frame: origin on the track bed at the track's start, x along the track, y up (radial), z = x × y;
//  - orbit frame: the Moon's centre at the origin, the track's end (the low point) at -y, moving +x.
// Positions in the Moon's body-fixed frame come from the polar stereographic map coordinates.

export type TerrainMeta = {
  R: number; jd: number; start: [number, number]; heading: number; length: number;
  profile: { s: number[]; z: number[]; exit: number }; u: number[]; v: number[]; zmin: number; zstep: number;
};

type V3 = [number, number, number];
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const scale = (a: V3, k: number): V3 => [a[0] * k, a[1] * k, a[2] * k];
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a: V3): V3 => scale(a, 1 / Math.hypot(a[0], a[1], a[2]));

function interval(a: number[], value: number) {
  let lo = 0, hi = a.length - 2;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (a[mid] <= value) lo = mid; else hi = mid - 1;
  }
  return lo;
}

export class Site {
  meta: TerrainMeta;
  fwd: [number, number]; left: [number, number];
  origin: V3; ex: V3; ey: V3; ez: V3;          // launch frame, in body-fixed coordinates
  ox: V3; oy: V3; oz: V3;                      // orbit frame axes
  exitUp: THREE.Vector3; exitFwd: THREE.Vector3; exitPos: THREE.Vector3; // in the launch frame

  constructor(meta: TerrainMeta) {
    const { s, z, exit } = meta.profile;
    if (s.length !== z.length || Math.abs(s[exit] - meta.length) > 1e-4 || exit >= s.length - 1)
      throw new Error("Invalid launch and recovery profile");
    this.meta = meta;
    const h = (meta.heading * Math.PI) / 180;
    this.fwd = [Math.cos(h), Math.sin(h)];
    this.left = [-Math.sin(h), Math.cos(h)];
    const [sx, sy] = meta.start;
    const up = this.unit(sx, sy);
    this.origin = scale(up, meta.R + meta.profile.z[0]);
    this.ey = up;
    this.ex = this.tangent(sx, sy);
    this.ez = cross(this.ex, this.ey);
    const L = meta.length, ex = sx + this.fwd[0] * L, ey = sy + this.fwd[1] * L;
    const P = this.unit(ex, ey), H = this.tangent(ex, ey);
    this.ox = H; this.oy = scale(P, -1); this.oz = cross(this.ox, this.oy);
    const zEnd = meta.profile.z[meta.profile.exit];
    this.exitPos = this.toLaunch(scale(P, meta.R + zEnd));
    this.exitUp = this.dirToLaunch(P);
    this.exitFwd = this.dirToLaunch(H);
  }

  /** Polar stereographic (south) -> unit vector, body-fixed. */
  unit(x: number, y: number): V3 {
    const R = this.meta.R, rho = Math.hypot(x, y), lat = 2 * Math.atan(rho / (2 * R)) - Math.PI / 2, lon = Math.atan2(x, y);
    return [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
  }
  /** The horizontal direction along the track at a map point, body-fixed. */
  tangent(x: number, y: number): V3 {
    const P = this.unit(x, y), Q = this.unit(x + this.fwd[0], y + this.fwd[1]);
    const d = sub(Q, P);
    return norm(sub(d, scale(P, dot(d, P))));
  }
  toLaunch(p: V3, out = new THREE.Vector3()) {
    const d = sub(p, this.origin);
    return out.set(dot(d, this.ex), dot(d, this.ey), dot(d, this.ez));
  }
  dirToLaunch(d: V3 | THREE.Vector3, out = new THREE.Vector3()) {
    const a: V3 = Array.isArray(d) ? d : [d.x, d.y, d.z];
    return out.set(dot(a, this.ex), dot(a, this.ey), dot(a, this.ez));
  }
  dirToOrbit(d: V3 | THREE.Vector3, out = new THREE.Vector3()) {
    const a: V3 = Array.isArray(d) ? d : [d.x, d.y, d.z];
    return out.set(dot(a, this.ox), dot(a, this.oy), dot(a, this.oz));
  }
  /** Rotation matrices (body-fixed -> frame), as 4x4 for building orientations. */
  launchBasis() { return new THREE.Matrix4().set(...this.ex, 0, ...this.ey, 0, ...this.ez, 0, 0, 0, 0, 1); }
  orbitBasis() { return new THREE.Matrix4().set(...this.ox, 0, ...this.oy, 0, ...this.oz, 0, 0, 0, 0, 1); }

  /** The track at distance s along it: bed position, up and forward, in the launch frame. */
  trackAt(s: number, pos: THREE.Vector3, up?: THREE.Vector3, fwd?: THREE.Vector3) {
    const { s: stations, z } = this.meta.profile;
    const i = interval(stations, s), ds = stations[i + 1] - stations[i];
    const t = THREE.MathUtils.clamp((s - stations[i]) / ds, 0, 1);
    const zz = z[i] * (1 - t) + z[i + 1] * t;
    const x = this.meta.start[0] + this.fwd[0] * s, y = this.meta.start[1] + this.fwd[1] * s;
    const P = this.unit(x, y);
    this.toLaunch(scale(P, this.meta.R + zz), pos);
    if (up) this.dirToLaunch(P, up);
    if (fwd) {
      const slope = (z[i + 1] - z[i]) / ds;
      const H = this.tangent(x, y);
      this.dirToLaunch(norm([H[0] + P[0] * slope, H[1] + P[1] * slope, H[2] + P[2] * slope]), fwd);
    }
    return pos;
  }
}

/** How far below the 1737.4 km sphere the scene's Moon is drawn here: below the lowest ground in the
 * terrain (zmin, -4171 m), so the sphere never shows through it. The terrain's outer edge comes down to it. */
export const SINK = -4500;
// Overlap the sphere instead of aiming at its nominal radius. The coarser
// 128-row globe on the pad falls ~131 m inside that radius between rings.
const SKIRT = SINK - 160;

/** The terrain mesh: positions in the launch frame, baked sunlight as vertex colours. */
export function terrainGeometry(site: Site, bin: ArrayBuffer) {
  const { u, v, zmin, zstep, R, start } = site.meta;
  const nu = u.length, nv = v.length, n = nu * nv;
  if (bin.byteLength !== n * 3) throw new Error("Invalid terrain size");
  const hq = new Uint16Array(bin, 0, n), lit = new Uint8Array(bin, n * 2, n);
  const pos = new Float32Array(n * 3), col = new Float32Array(n * 3), uv = new Float32Array(n * 2);
  const p = new THREE.Vector3();
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
    const k = j * nu + i;
    const x = start[0] + site.fwd[0] * u[i] + site.left[0] * v[j], y = start[1] + site.fwd[1] * u[i] + site.left[1] * v[j];
    const edge = i === 0 || j === 0 || i === nu - 1 || j === nv - 1;   // a skirt down to the sunk Moon sphere
    site.toLaunch(scale(site.unit(x, y), R + (edge ? SKIRT : zmin + hq[k] * zstep)), p);
    pos.set([p.x, p.y, p.z], k * 3);
    const c = 0.02 + 0.98 * (lit[k] / 255);   // the shadows get only earthshine
    col.set([c, c, c], k * 3);
    uv.set([p.x / 23, p.z / 23], k * 2);
  }
  const idx = new Uint32Array((nu - 1) * (nv - 1) * 6);
  let m = 0;
  for (let j = 0; j < nv - 1; j++) for (let i = 0; i < nu - 1; i++) {
    const a = j * nu + i, b = a + 1, c = a + nu, d = c + 1;
    idx.set([a, b, c, b, d, c], m); m += 6;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  g.computeVertexNormals();
  return g;
}

/** Use the actual two triangles of the containing cell. The launch frame is a tangent
 * plane, so (x,-z) is only an approximation to the stereographic grid coordinates. */
export function surfaceOf(site: Site, geometry: THREE.BufferGeometry) {
  const p = geometry.getAttribute("position"), { u, v } = site.meta, nu = u.length;
  const row = v.indexOf(0) * nu;
  const along = u.map((_, i) => p.getX(row + i));
  return (x: number, z: number) => {
    const col = interval(along, x);
    let lo = 0, hi = v.length - 2;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (p.getZ(mid * nu + col) >= z) lo = mid; else hi = mid - 1;
    }
    function height(a: number, b: number, c: number) {
      const ax = p.getX(a), az = p.getZ(a);
      const bx = p.getX(b) - ax, bz = p.getZ(b) - az, cx = p.getX(c) - ax, cz = p.getZ(c) - az;
      const det = bx * cz - bz * cx;
      const r = ((x - ax) * cz - (z - az) * cx) / det, s = ((z - az) * bx - (x - ax) * bz) / det;
      if (r >= -1e-6 && s >= -1e-6 && r + s <= 1.000001) return (1 - r - s) * p.getY(a) + r * p.getY(b) + s * p.getY(c);
    }
    for (let j = Math.max(0, lo - 1); j <= Math.min(v.length - 2, lo + 1); j++) {
      for (let i = Math.max(0, col - 1); i <= Math.min(nu - 2, col + 1); i++) {
        const a = j * nu + i, b = a + 1, c = a + nu, d = c + 1;
        const y = height(a, b, c) ?? height(b, d, c);
        if (y !== undefined) return y;
      }
    }
    return undefined;
  };
}

/** Share vertices and normals across tile boundaries but cull each tile separately,
 * especially for the 16 m wide shadow pass that follows the craft. */
export function terrainTiles(site: Site, g: THREE.BufferGeometry, material: THREE.Material) {
  const group = new THREE.Group(), { u, v } = site.meta, p = new THREE.Vector3();
  const nu = u.length, index = g.index!.array;
  for (let y = 0; y < v.length - 1; y += 48) for (let x = 0; x < nu - 1; x += 80) {
    const w = Math.min(80, nu - 1 - x), h = Math.min(48, v.length - 1 - y);
    const tile = new THREE.BufferGeometry(), indices = new Uint32Array(w * h * 6);
    for (const [name, attribute] of Object.entries(g.attributes)) tile.setAttribute(name, attribute);
    const box = new THREE.Box3();
    for (let j = 0; j <= h; j++) {
      const k = ((y + j) * (nu - 1) + x) * 6;
      if (j < h) indices.set(index.subarray(k, k + w * 6), j * w * 6);
      for (let i = 0; i <= w; i++) box.expandByPoint(p.fromBufferAttribute(g.attributes.position, (y + j) * nu + x + i));
    }
    tile.setIndex(new THREE.BufferAttribute(indices, 1));
    tile.boundingSphere = box.getBoundingSphere(new THREE.Sphere());
    const mesh = new THREE.Mesh(tile, material);
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
  return group;
}

/** A tileable regolith texture: fine grain and small pits, drawn once on a canvas. */
export function regolithTexture(size = 512) {
  const c = document.createElement("canvas"); c.width = c.height = size;
  const ctx = c.getContext("2d")!;
  const img = ctx.createImageData(size, size);
  let seed = 11;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  // Periodic value noise, a few octaves.
  const oct = [4, 8, 16, 32, 64, 128].map((cells, o) => {
    const g = Array.from({ length: cells * cells }, rnd);
    return { cells, g, amp: 0.5 ** (o * 0.7) };
  });
  const f = new Float32Array(size * size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    let s = 0;
    for (const { cells, g, amp } of oct) {
      const fx = (x / size) * cells, fy = (y / size) * cells, x0 = Math.floor(fx), y0 = Math.floor(fy);
      const tx = fx - x0, ty = fy - y0, sx = tx * tx * (3 - 2 * tx), sy = ty * ty * (3 - 2 * ty);
      const at = (i: number, j: number) => g[((j % cells) * cells) + (i % cells)];
      const a = at(x0, y0), b = at(x0 + 1, y0), cc = at(x0, y0 + 1), d = at(x0 + 1, y0 + 1);
      s += amp * (a + (b - a) * sx + (cc - a) * sy + (a - b - cc + d) * sx * sy);
    }
    f[y * size + x] = s;
  }
  // Small craters: a dark floor and a bright rim, wrapped at the edges.
  for (let k = 0; k < 140; k++) {
    const cx = rnd() * size, cy = rnd() * size, r = 2 + 18 * rnd() ** 3;
    for (let dy = -r * 1.4; dy <= r * 1.4; dy++) for (let dx = -r * 1.4; dx <= r * 1.4; dx++) {
      const d = Math.hypot(dx, dy) / r;
      if (d > 1.4) continue;
      const x = ((Math.round(cx + dx) % size) + size) % size, y = ((Math.round(cy + dy) % size) + size) % size;
      f[y * size + x] += d < 1 ? -0.25 * (1 - d * d) : 0.18 * (1.4 - d) / 0.4;
    }
  }
  let lo = Infinity, hi = -Infinity;
  for (const x of f) { lo = Math.min(lo, x); hi = Math.max(hi, x); }
  for (let i = 0; i < f.length; i++) {
    const g = Math.round(255 * (0.62 + 0.38 * (f[i] - lo) / (hi - lo)));
    img.data.set([g, g, g, 255], i * 4);
  }
  ctx.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

/** Four strips across the same 3 m repeat. Fine hardware near the camera is
 * instanced separately. Mipmaps remove the seams as the track recedes. */
export function trackTexture() {
  const c = document.createElement("canvas");
  c.width = 1024; c.height = 512;
  const ctx = c.getContext("2d")!;
  function panel(color: string, x: number, y: number, w: number, h: number) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
  }
  panel("#50535b", 0, 0, 1024, 512);
  for (let k = 0; k < 3; k++) {
    const x = k * 1024 / 3;
    panel("#24282e", x, 0, 5, 240);
    for (const y of [14, 43, 197, 226]) {
      panel("#252a30", x + 16, y, 42, 5);
      panel("#b2b6bd", x + 19, y, 10, 4);
    }
  }
  for (const y of [26, 214]) panel("#a4a9ab", 0, y, 1024, 4);
  panel("#b0b5bf", 0, 256, 1024, 64);
  panel("#555c67", 0, 264, 1024, 6);
  panel("#686f75", 0, 306, 1024, 6);
  panel("#292e38", 0, 336, 1024, 84);
  for (let k = 0; k < 16; k++) {
    panel("#646870", 64 * k + 5, 340, 55, 76);
    panel("#878e97", 64 * k + 5, 340, 4, 76);
  }
  panel("#363942", 0, 440, 1024, 72);
  const map = new THREE.CanvasTexture(c);
  map.wrapS = THREE.RepeatWrapping;
  map.anisotropy = 8;
  map.colorSpace = THREE.SRGBColorSpace;
  return map;
}

/** Sweep a bed, two rails and central stator along the cut. Separate the
 * rectangular faces so hard edges survive lighting at grazing angles. */
export function trackGeometry(site: Site, s0: number, s1: number, step = 10) {
  // Centre, width, bottom, top, first and last pixels of the top surface.
  const parts = [[0, 2.4, -0.1, 0.07, 1, 239], [-0.45, 0.08, 0.07, 0.19, 257, 319],
    [0.45, 0.08, 0.07, 0.19, 257, 319], [0, 0.30, 0.07, 0.18, 337, 419]];
  const pos: number[] = [], idx: number[] = [], uv: number[] = [];
  const p = new THREE.Vector3(), up = new THREE.Vector3(), fwd = new THREE.Vector3(), side = new THREE.Vector3();
  const corner = new THREE.Vector3(), stride = parts.length * 8;
  for (let i = 0; i <= Math.ceil((s1 - s0) / step); i++) {
    const s = Math.min(s0 + i * step, s1);
    site.trackAt(s, p, up, fwd);
    side.crossVectors(fwd, up).normalize();
    for (const [c, w, b, t, start, end] of parts) {
      const points = [[c - w / 2, b], [c + w / 2, b], [c + w / 2, t], [c - w / 2, t]];
      for (let j = 0; j < 4; j++) {
        const k = pos.length / 3;
        for (const n of [0, 1]) {
          const [z, y] = points[(j + n) % 4];
          corner.copy(p).addScaledVector(side, z).addScaledVector(up, y);
          pos.push(corner.x, corner.y, corner.z);
          uv.push(s / 3, 1 - (j === 2 ? (n ? end : start) : 470) / 512);
        }
        if (i) idx.push(k - stride, k, k - stride + 1, k - stride + 1, k, k + 1);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}
