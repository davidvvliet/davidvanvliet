// Offline check of the published gallery models. From frontend run
// npx tsx scripts/blender/check-stack.ts
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { installedPart, inspectionGap, interfaceHeight, packStage } from "../../app/models/stack";
import { compose, presentation } from "../../app/models/presentation";

const bounds = (o: THREE.Object3D) => new THREE.Box3().setFromObject(o, true);

async function check(probe: string, count: number, height: number) {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  loader.register(() => ({ name: "NoImages", loadMaterial: async () => new THREE.MeshBasicMaterial() }));
  const bytes = Uint8Array.from(readFileSync("public/models/" + probe + ".glb"));
  const { scene } = await loader.parseAsync(bytes.buffer, "");
  const original = bounds(scene);
  const stage = packStage(scene);
  const packed = bounds(stage);
  assert(packed.min.distanceTo(original.min) < .0001 && packed.max.distanceTo(original.max) < .0001);
  assert(Math.abs(packed.min.y) < .005, "Stage origin moved");
  assert(Math.abs(packed.max.y - height) < .005, "Stack interface or tip height changed");
  const nozzles: THREE.Object3D[] = [];
  let calls = 0, triangles = 0, batched = 0;
  scene.traverse(o => {
    if (o.name.endsWith("_nozzle")) nozzles.push(o);
    if (o instanceof THREE.Mesh) {
      calls++;
      triangles += (o.geometry.index?.count ?? o.geometry.attributes.position.count) / 3;
    }
  });
  assert.equal(nozzles.length, count);
  stage.traverse(o => { if (o instanceof THREE.Mesh) batched += o.geometry.index.count / 3; });
  assert.equal(triangles, batched);
  assert(stage.children.length <= 40, "Unexpected draw cost");
  // Cast from the actual preset camera into each nozzle. Hits on the
  // interior bell must still identify the right engine after packing.
  const view = presentation(probe).views!.find(v => v.label === "Engine bay")!;
  const { target, dir, dist } = compose(view, packed.getBoundingSphere(new THREE.Sphere()), 35, 1);
  const eye = target.addScaledVector(dir, dist);
  assert.equal(new Set(nozzles.map(o => installedPart(o))).size, count, "Duplicate engine station");
  for (const nozzle of nozzles) {
    const box = bounds(nozzle);
    const point = box.getCenter(new THREE.Vector3());
    point.y = box.min.y;
    const ray = new THREE.Raycaster(eye, point.sub(eye).normalize());
    const hit = ray.intersectObject(stage)[0];
    const id = installedPart(nozzle);
    assert(id && hit, "No engine hit for " + nozzle.name);
    assert.equal(installedPart(hit.object, hit.faceIndex), id, "Wrong engine at " + nozzle.name);
  }
  console.log(probe, count, "picks,", triangles, "triangles,", calls, "draws to", stage.children.length);
}

async function main() {
  // The two entry points should produce the same camera in booster coordinates.
  const ship = presentation("starship"), booster = presentation("superheavy");
  for (const separated of [true, false]) {
    const camera = (v: typeof ship) => separated ? v.separated! : v.views!.find(w => w.label === "Full stack")!;
    const a = camera(ship), b = camera(booster);
    assert.deepEqual(a.direction, b.direction);
    assert.equal(a.radius, b.radius);
    const fromShip = new THREE.Vector3().fromArray(a.target!);
    fromShip.y += interfaceHeight + (separated ? inspectionGap : 0);
    assert(fromShip.distanceTo(new THREE.Vector3().fromArray(b.target!)) < .001);
  }
  await check("starship", 6, 52.1);
  await check("superheavy", 33, interfaceHeight);
}
void main();
