// npx tsx scripts/blender/check-exhibits.ts (from frontend)
// Read the exact meshopt files the viewer receives, without a network or GPU.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { exhibitGroup, packExhibit } from "../../app/models/batches";
import { powerAt, sequence } from "../../app/models/voyager";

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
// Cast through the centres of the glazing on the compressed model. This
// catches an intact backing skin even when the panes themselves are transparent.
function airframe(scene: THREE.Group) {
  const meshes = (names: string[]) => names.map(name => {
    const node = scene.getObjectByName(name);
    assert(node, name);
    return node;
  });
  const frame = meshes(["pressure_shell", "cockpit_lining", "window_reveals", "nose_ribs", "nose_rim"]);
  const panes = meshes(["cockpit_glazing", "nose_glass"]);
  const sight = (origin: THREE.Vector3, dir: THREE.Vector3) => {
    const ray = new THREE.Raycaster(origin, dir);
    assert.equal(ray.intersectObjects(frame).length, 0, "Blocked pane");
    assert(ray.intersectObjects(panes).length > 0, "Missing pane");
  };
  for (const side of [-1, 1]) {
    for (const d of [.594, 1.12, 1.68, 2.26, 4.95]) {
      for (const a of d > 4 ? [.19] : d > 2 ? [.37] : [.37, .774, 1.278]) {
        sight(new THREE.Vector3(12-d, 2.82, 0), new THREE.Vector3(0, Math.sin(a), -side*Math.cos(a)));
      }
    }
  }
  for (const [y, z] of [[.1, .14], [0, -.34], [.64, .01], [-.64, .01], [.33, .48], [-.33, .48], [.41, -.46], [-.41, -.46]]) {
    sight(new THREE.Vector3(10.25, 2.88+z, -y), new THREE.Vector3(1, 0, 0));
  }
  for (const truck of ["nose", "port", "starboard"]) {
    for (const side of ["l", "r"]) {
      const wheel = bounds(meshes([`tire_${truck}_${side}`])[0]);
      assert(Math.abs(wheel.min.y) < .001 && wheel.max.y > .8, "Tire lost ground contact");
    }
  }
}
function voyagerBus(scene: THREE.Group, packed: THREE.Group) {
  assert(!scene.getObjectByName("hga"), "Exterior in bus download");
  for (const [name, x, z] of [["tape_supply", .631, .330], ["tape_takeup", .508, .499]] as const) {
    const pivot = packed.getObjectByName(name)!;
    assert.equal(pivot.parent?.name, "recorder");
    assert(position(pivot).distanceTo(new THREE.Vector3(x, .17, z)) < .002, "Reel off spindle");
    const box = bounds(pivot);
    pivot.rotation.y = Math.PI / 2;
    assert(bounds(pivot).getCenter(new THREE.Vector3()).distanceTo(box.getCenter(new THREE.Vector3())) < .002);
    pivot.rotation.y = 0;
  }
  const tank = bounds(scene.getObjectByName("hydrazine_sphere")!);
  assert(Math.abs(tank.getSize(new THREE.Vector3()).x - .7112) < .002);
  for (const bank of ["a", "b"] as const) {
    for (const tape of [false, true]) {
      const steps = sequence(tape, bank, tape ? 8 : -84);
      for (const step of steps) assert(packed.getObjectByName(step.to), step.to);
      assert.equal(steps[1].readout.length, 18);
      assert.equal(steps[3].readout.length, 16);
      assert(steps[4].readout.endsWith(tape ? "8918" : "FFEB"));
    }
  }
  assert.equal(sequence(false, "b", 50)[3].readout, "0000000000110010");
  assert.deepEqual([1977, 1997, 2023].map(powerAt), [475, 335, 225]);
  for (let y = 1978; y <= 2023; y++) assert(powerAt(y) < powerAt(y - 1));
}

async function check(probe: string) {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  loader.register(() => ({ name: "NoImages", loadMaterial: async () => new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }) }));
  const bytes = Uint8Array.from(readFileSync(`public/models/${probe}.glb`));
  const { scene } = await loader.parseAsync(bytes.buffer, "");
  const packed = packExhibit(scene, probe.replace("internal/", ""));
  sameBox(bounds(scene), bounds(packed));
  const before = count(scene), after = count(packed);
  assert.equal(before.triangles, after.triangles);
  // Instruments sharing a finish may already be packed in Blender.
  assert(after.draws <= 64 && (probe.startsWith("internal/") || probe === "rs25" ? after.draws <= before.draws : after.draws < before.draws), "Unexpected draw cost");
  console.log(probe, after.triangles, "triangles,", before.draws, "draws to", after.draws);
  const pivot = (name: string) => {
    const src = scene.getObjectByName(name)!, dst = packed.getObjectByName(name)!;
    assert(src && dst, name + " pivot missing");
    assert(position(src).distanceTo(position(dst)) < .0001);
    sameBox(bounds(src), bounds(dst));
    return dst;
  };
  if (probe === "perseverance" || probe.endsWith("voyager") || probe === "sls" || probe === "rs25") {
    if (probe === "sls") {
      assert.equal(after.draws, 47);
      assert.equal(packed.children.length, 9);
      assert.equal(packed.getObjectByName("core")?.userData.core, true);
    }
    if (probe === "rs25") {
      assert(bytes.length <= 750_000);
      assert(readFileSync("public/models/grid/rs25.glb").length <= 210_000);
      assert.equal(packed.children.length, 9);
      assert.equal(packed.getObjectByName("powerhead")?.userData.core, true);
      assert(Math.abs(bounds(packed).getSize(new THREE.Vector3()).y - 4.27) < .001);
      assert(Math.abs(bounds(scene.getObjectByName("bell_interior")!).getSize(new THREE.Vector3()).x - 2.29) < .001);
    }
    if (probe === "perseverance") cameras(scene);
    if (probe === "voyager") {
      assert(bytes.length <= 1_290_000);
      assert(readFileSync("public/models/grid/voyager.glb").length <= 180_000);
      for (const name of ["science_boom", "scan_post", "golden_record"]) assert.equal(scene.getObjectByName(name)?.parent, scene);
      assert(!scene.getObjectByName("tape_supply"));
      // The inter-unit leads span the gap between the three housings.
      const generators = [1, 2, 3].map(i => bounds(scene.getObjectByName("rtg_" + i + "_fins")!));
      for (const fins of generators) assert(Math.abs(fins.max.x - fins.min.x - .406) < .001);
      assert(generators[0].max.z < generators[1].min.z && generators[1].max.z < generators[2].min.z);
    }
    if (probe === "internal/voyager") {
      assert(bytes.length <= 750_000);
      voyagerBus(scene, packed);
    }
    const assemblies = new Map<string, THREE.Box3>();
    scene.traverse(o => {
      if (!(o instanceof THREE.Mesh)) return;
      const name = exhibitGroup(o, scene);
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
    airframe(scene);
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
  for (const probe of ["flyer", "lrv", "b29", "perseverance", "voyager", "internal/voyager", "rs25", "sls"]) await check(probe);
}
void main();
