import * as THREE from "three";

// SpaceX V3 vehicle summary, p. 20. Both models use +X for the windward
// side. The ship's skirt sits at Y=0 and the booster's bells at Y=0.
// https://www.nationalacademies.org/cdn/materials/a1f3af75-9ea8-40f0-a966-3ae70c7112e0#page=20
export const interfaceHeight = 72.3;
export const inspectionGap = 7.2; // display spacing only
export const isStage = (name: string) => name === "starship" || name === "superheavy";

type Range = { end: number; engine?: string };
const picks = new WeakMap<THREE.Object3D, Range[]>();

export function installedPart(node: THREE.Object3D | null, face?: number | null): string | undefined {
  if (node && face != null) {
    const list = picks.get(node);
    if (list) return list.find(entry => face < entry.end)?.engine;
  }
  // GLTFLoader can name the submeshes of every multi-material nozzle
  // after the first engine. The outer node identifies the actual station.
  let station: string | undefined;
  for (let o = node; o; o = o.parent) {
    const match = /^(ship_engine_(?:sl|vac)_\d+|booster_engine_\d+)_/.exec(o.name);
    if (match) station = match[1];
  }
  return station;
}

// Only the two rigid stages use this path. Pack each finish into one draw,
// retaining a triangle-to-engine lookup for pointer hits. Read attributes via
// Three to decode normalized integers in compressed GLBs. Write directly into
// the final buffers, leaving the loader's shared geometry and materials alone.
export function packStage(source: THREE.Group) {
  source.updateMatrixWorld(true);
  const batches = new Map<THREE.Material, THREE.Mesh[]>();
  source.traverseVisible(o => {
    if (!(o instanceof THREE.Mesh)) return;
    const group = batches.get(o.material) ?? [];
    group.push(o);
    batches.set(o.material, group);
  });
  const stage = new THREE.Group();
  const v = new THREE.Vector3(), transform = new THREE.Matrix3();
  for (const [material, parts] of batches) {
    let vertices = 0, indices = 0;
    for (const {geometry: g} of parts) {
      vertices += g.attributes.position.count;
      indices += g.index?.count ?? g.attributes.position.count;
    }
    const points = new THREE.BufferAttribute(new Float32Array(vertices * 3), 3);
    const normals = new THREE.BufferAttribute(new Float32Array(vertices * 3), 3);
    const uvs = parts.some(p => p.geometry.attributes.uv)
      ? new THREE.BufferAttribute(new Float32Array(vertices * 2), 2) : null;
    const index = vertices >= 65535 ? new Uint32Array(indices) : new Uint16Array(indices);
    const ranges: Range[] = [];
    let offset = 0, cursor = 0;
    for (const part of parts) {
      const { position, normal, uv } = part.geometry.attributes;
      const src = part.geometry.index;
      transform.getNormalMatrix(part.matrixWorld);
      for (let i = 0; i < position.count; i++) {
        v.fromBufferAttribute(position, i).applyMatrix4(part.matrixWorld);
        points.setXYZ(offset + i, v.x, v.y, v.z);
        v.fromBufferAttribute(normal, i).applyNormalMatrix(transform);
        normals.setXYZ(offset + i, v.x, v.y, v.z);
        if (uv && uvs) uvs.setXY(offset + i, uv.getX(i), uv.getY(i));
      }
      const mirrored = part.matrixWorld.determinant() < 0;
      for (let i = 0; i < (src?.count ?? position.count); i += 3) {
        index[cursor++] = offset + (src ? src.getX(i) : i);
        const b = i + (mirrored ? 2 : 1), c = i + (mirrored ? 1 : 2);
        index[cursor++] = offset + (src ? src.getX(b) : b);
        index[cursor++] = offset + (src ? src.getX(c) : c);
      }
      ranges.push({ end: cursor / 3, engine: installedPart(part) });
      offset += position.count;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", points);
    geo.setAttribute("normal", normals);
    if (uvs) geo.setAttribute("uv", uvs);
    geo.setIndex(new THREE.BufferAttribute(index, 1));
    const mesh = new THREE.Mesh(geo, material);
    mesh.name = material.name;
    picks.set(mesh, ranges);
    stage.add(mesh);
  }
  return stage;
}
