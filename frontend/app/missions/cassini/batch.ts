import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

// A flight moves entire assemblies, never their individual fasteners. Combine the
// static siblings sharing each material after the moving groups have been split.
// Float copies are necessary before transforming quantized GLB coordinates.
export function batchRigidParts(group: THREE.Object3D) {
  const batches = new Map<THREE.Material, THREE.Mesh[]>();
  for (const obj of group.children) {
    if (!(obj instanceof THREE.Mesh) || !obj.visible || Array.isArray(obj.material)) continue;
    const siblings = batches.get(obj.material) ?? [];
    siblings.push(obj);
    batches.set(obj.material, siblings);
  }
  for (const [material, siblings] of batches) {
    if (siblings.length < 2) continue;
    const parts = siblings.map(mesh => {
      const geo = new THREE.BufferGeometry();
      for (const name of ['position', 'normal', 'uv']) {
        const attr = mesh.geometry.getAttribute(name);
        if (!attr) continue;
        const floats = new THREE.BufferAttribute(new Float32Array(attr.count * attr.itemSize), attr.itemSize);
        for (let i = 0; i < attr.count; i++) {
          for (let k = 0; k < attr.itemSize; k++) floats.setComponent(i, k, attr.getComponent(i, k));
        }
        geo.setAttribute(name, floats);
      }
      geo.setIndex(mesh.geometry.index);
      mesh.updateMatrix();
      return geo.applyMatrix4(mesh.matrix);
    });
    const combined = mergeGeometries(parts);
    if (!combined) continue;
    for (const mesh of siblings) {
      group.remove(mesh);
      mesh.geometry.dispose();
    }
    group.add(new THREE.Mesh(combined, material));
  }
}
