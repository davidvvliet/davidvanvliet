import * as THREE from "three";
import { groupOf, tagged } from "./parts";

// Merge the rigid meshes under a single pivot into one draw per finish.
// The inputs are shared with the gallery. Decode normalized GLB attributes
// with Three and write directly into the final buffers without mutating them.
type Range = { end: number; part: THREE.Mesh };
export function batch(root: THREE.Group, meshes: THREE.Mesh[], record?: (mesh: THREE.Mesh, ranges: Range[]) => void) {
  const batches = new Map<THREE.Material, THREE.Mesh[]>();
  for (const o of meshes) {
    // GLTFLoader splits each glTF primitive into a single-material mesh.
    if (Array.isArray(o.material)) throw new Error("Expected one material per glTF primitive");
    const group = batches.get(o.material) ?? [];
    group.push(o);
    batches.set(o.material, group);
  }
  root.updateWorldMatrix(true, false);
  const inverse = root.matrixWorld.clone().invert();
  const local = new THREE.Matrix4();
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
      local.multiplyMatrices(inverse, part.matrixWorld);
      transform.getNormalMatrix(local);
      for (let i = 0; i < position.count; i++) {
        v.fromBufferAttribute(position, i).applyMatrix4(local);
        points.setXYZ(offset + i, v.x, v.y, v.z);
        v.fromBufferAttribute(normal, i).applyNormalMatrix(transform);
        normals.setXYZ(offset + i, v.x, v.y, v.z);
        if (uv && uvs) uvs.setXY(offset + i, uv.getX(i), uv.getY(i));
      }
      const mirrored = local.determinant() < 0;
      for (let i = 0; i < (src?.count ?? position.count); i += 3) {
        index[cursor++] = offset + (src ? src.getX(i) : i);
        const b = i + (mirrored ? 2 : 1), c = i + (mirrored ? 1 : 2);
        index[cursor++] = offset + (src ? src.getX(b) : b);
        index[cursor++] = offset + (src ? src.getX(c) : c);
      }
      if (record) ranges.push({ end: cursor / 3, part });
      offset += position.count;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", points);
    geo.setAttribute("normal", normals);
    if (uvs) geo.setAttribute("uv", uvs);
    geo.setIndex(new THREE.BufferAttribute(index, 1));
    const mesh = new THREE.Mesh(geo, material);
    mesh.name = material.name;
    record?.(mesh, ranges);
    root.add(mesh);
  }
}

export const isExhibit = (probe: string) => ["lrv", "flyer", "b29", "perseverance", "voyager", "rs25", "sls"].includes(probe);

const pivots = new Set(["bay_port", "bay_starboard", "propeller_left", "propeller_right", "tape_supply", "tape_takeup"]);

// Telecom spans three non-adjacent bays. Let each transponder travel
// with its own bay while keeping the main radio rack separately selectable.
export function exhibitGroup(node: THREE.Object3D, source: THREE.Group) {
  const part = tagged(node);
  if (part?.userData.assembly === "radio" && part.name.startsWith("transponder_")) return part.name;
  return groupOf(node, source);
}

// Unlike a rigid gallery card, the detail view retains the aircraft pivots,
// nested camera joints and the separately selectable Perseverance assemblies.
export function packExhibit(source: THREE.Group, probe: string) {
  source.updateMatrixWorld(true);
  const scene = new THREE.Group();
  const groups = new Map<string, THREE.Group>();
  const meshes = new Map<THREE.Group, THREE.Mesh[]>();
  const assemblies = probe === "perseverance" || probe === "voyager" || probe === "rs25" || probe === "sls";
  function visit(node: THREE.Object3D, root: THREE.Group) {
    if (!node.visible) return;
    const joint = pivots.has(node.name) || typeof node.userData.joint_move_to === "number";
    // Reels turn within the selectable recorder, so establish the parent
    // assembly before preserving the pivot and batching its descendants.
    if (assemblies && root === scene && (joint || node instanceof THREE.Mesh)) {
      const name = exhibitGroup(node, source);
      if (!groups.has(name)) {
        const part = new THREE.Group();
        part.name = name;
        part.userData = { ...tagged(node)?.userData, assembly: name };
        groups.set(name, part);
        scene.add(part);
      }
      root = groups.get(name)!;
    }
    if (joint) {
      const pivot = new THREE.Group();
      pivot.name = node.name;
      pivot.userData = { ...node.userData };
      root.updateWorldMatrix(true, false);
      const local = root.matrixWorld.clone().invert().multiply(node.matrixWorld);
      local.decompose(pivot.position, pivot.quaternion, pivot.scale);
      root.add(pivot);
      root = pivot;
    }
    if (node instanceof THREE.Mesh) {
      if (!meshes.has(root)) meshes.set(root, []);
      meshes.get(root)!.push(node);
    }
    for (const child of node.children) visit(child, root);
  }
  visit(source, scene);
  for (const [root, list] of meshes) batch(root, list);
  return scene;
}
