// npx tsx scripts/blender/check-exhibits.ts (from frontend)
// Read the exact meshopt files the viewer receives, without a network or GPU.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { packExhibit } from "../../app/models/batches";
import { groupOf } from "../../app/models/parts";

const bounds = (o: THREE.Object3D) => new THREE.Box3().setFromObject(o, true);
const position = (o: THREE.Object3D) => o.getWorldPosition(new THREE.Vector3());
function sameBox(a: THREE.Box3, b: THREE.Box3) {
  assert(a.min.distanceTo(b.min) < 1e-4 && a.max.distanceTo(b.max) < 1e-4, "Geometry shifted");
}
function count(root: THREE.Object3D) {
  let draws = 0, triangles = 0;
  root.traverse(o => {
    if (!(o instanceof THREE.Mesh)) return;
    draws++;
    triangles += (o.geometry.index?.count ?? o.geometry.attributes.position.count) / 3;
  });
  return { draws, triangles };
}
function cameras(scene: THREE.Group) {
  // Maki et al., 2020, pp. 19–21. Lens centres, not the enclosing electronics box.
  const lens = (pair: string, side: string) => {
    const node = scene.getObjectByName(`hazcam_${pair}_${side}_glass`)!;
    const look = new THREE.Vector3(0, 1, 0).transformDirection(node.matrixWorld);
    const pitch = THREE.MathUtils.radToDeg(Math.asin(-look.y));
    const yaw = THREE.MathUtils.radToDeg(Math.atan2(look.x, Math.abs(look.z)));
    const rear = pair === "rear";
    assert(Math.abs(pitch - (rear ? 45 : 28)) < .1);
    assert(Math.abs(yaw - (rear ? 0 : side === "left" ? 10 : -10)) < .1);
    assert(rear ? look.z < 0 : look.z > 0);
    return position(node);
  };
  for (const pair of ["a", "b", "rear"]) {
    const baseline = lens(pair, "left").distanceTo(lens(pair, "right"));
    assert(Math.abs(baseline - (pair === "rear" ? .934 : .248)) < .001);
  }
}
async function check(probe: string) {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  loader.register(() => ({ name: "NoImages", loadMaterial: async () => new THREE.MeshBasicMaterial() }));
  const bytes = Uint8Array.from(readFileSync(`public/models/${probe}.glb`));
  const { scene } = await loader.parseAsync(bytes.buffer, "");
  const packed = packExhibit(scene, probe);
  sameBox(bounds(scene), bounds(packed));
  const before = count(scene), after = count(packed);
  assert.equal(before.triangles, after.triangles);
  assert(after.draws < before.draws && after.draws <= 64, "Unexpected draw cost");
  console.log(probe, after.triangles, "triangles,", before.draws, "draws to", after.draws);
  const pivot = (name: string) => {
    const src = scene.getObjectByName(name)!, dst = packed.getObjectByName(name)!;
    assert(src && dst, name + " pivot missing");
    assert(position(src).distanceTo(position(dst)) < .0001);
    sameBox(bounds(src), bounds(dst));
    return dst;
  };
  if (probe === "perseverance") {
    cameras(scene);
    const assemblies = new Map<string, THREE.Box3>();
    scene.traverse(o => {
      if (!(o instanceof THREE.Mesh)) return;
      const name = groupOf(o, scene);
      assemblies.set(name, (assemblies.get(name) ?? new THREE.Box3()).union(bounds(o)));
    });
    assert.equal(packed.children.length, assemblies.size);
    for (const part of packed.children) sameBox(assemblies.get(part.userData.assembly)!, bounds(part));
  } else if (probe === "lrv") {
    const pan = pivot("gcta_pan"), tilt = pivot("gcta_tilt");
    assert.equal(tilt.parent, pan);
    assert.equal(pan.userData.joint_move_to, 70);
    assert.equal(tilt.userData.joint_move_to, 42);
  } else if (probe === "flyer") {
    const left = pivot("propeller_left"), right = pivot("propeller_right");
    assert(Math.abs(left.position.distanceTo(right.position) - 3.048) < .001);
    left.rotation.z = Math.PI / 2;
    right.rotation.z = -Math.PI / 2;
    for (const blade of [left, right]) {
      const span = bounds(blade).getSize(new THREE.Vector3()).x;
      assert(Math.abs(span - 2.5908) < .005, "Blade did not turn around the shaft");
    }
  } else {
    for (const [leaf, sign] of [["bay_port", 1], ["bay_starboard", -1]] as const) {
      const door = pivot(leaf), hinge = position(door);
      door.rotation.x = sign * Math.PI / 2;
      assert(hinge.distanceTo(new THREE.Vector3(3.9, 1.88, -sign * 1.13)) < .0001);
      assert(position(door).distanceTo(hinge) < 1e-6);
      assert(bounds(door).min.y > 0 && bounds(door).max.y <= hinge.y + .1);
      assert(Math.abs(bounds(door).getCenter(new THREE.Vector3()).z) > 1);
    }
  }
}
async function main() {
  for (const probe of ["flyer", "lrv", "b29", "perseverance"]) await check(probe);
}
void main();
