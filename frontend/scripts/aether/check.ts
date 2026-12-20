// From frontend, run "npx tsx scripts/aether/check.ts" after changing the
// model, trajectory or terrain. This checks the illustration, not flight safety.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { Site, terrainGeometry, surfaceOf } from "../../app/models/aether/ground";
import { TRACK, BRAKE, V, T_SHOT, HALF_S, P_BURN, P_REVEAL, T_IN, SLOW, TOTAL, missionSeconds, sledStation } from "../../app/models/aether/flight";

const read = (path: string) => Uint8Array.from(readFileSync("public/models/" + path)).buffer;
function close(a: number, b: number, tolerance = 1e-4) {
  assert(Math.abs(a - b) <= tolerance, `${a} vs ${b} ± ${tolerance}`);
}

async function check() {
  const site = new Site(JSON.parse(readFileSync("public/models/aether-launch/terrain.json", "utf8")));
  const g = terrainGeometry(site, read("aether-launch/terrain.bin"));
  const surface = surfaceOf(site, g);
  const ground = new THREE.Mesh(g, new THREE.MeshBasicMaterial());
  const stations = site.meta.profile.s;
  close(site.meta.length, TRACK);
  close(stations[site.meta.profile.exit], TRACK);
  close(stations[stations.length - 1], TRACK + V ** 2 / (2 * BRAKE));
  const p = new THREE.Vector3(), up = new THREE.Vector3(), forward = new THREE.Vector3(), side = new THREE.Vector3();
  site.trackAt(TRACK, p, up, forward);
  close(p.distanceTo(site.exitPos), 0);
  close(missionSeconds(T_SHOT + SLOW), T_SHOT + SLOW / 10);
  close(missionSeconds(P_BURN - 1e-8), T_SHOT + HALF_S);
  close(missionSeconds(P_REVEAL), T_IN);
  close(sledStation(T_SHOT), TRACK);
  close(sledStation(T_SHOT + V / BRAKE), stations[stations.length - 1]);
  let lastTime = -1, lastStation = -1;
  for (let t = 0; t <= TOTAL + 1; t += 1 / 240) {
    const time = missionSeconds(t), station = sledStation(time);
    assert(time > lastTime && station >= lastStation, `Time or sled reversed at ${t}`);
    lastTime = time; lastStation = station;
  }

  // Decode the actual compressed geometry, skipping image requests in Node.
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  loader.register(() => ({ name: "NoImages", loadMaterial: async () => new THREE.MeshBasicMaterial() }));
  const { scene } = await loader.parseAsync(read("aether.glb"), "");
  scene.updateMatrixWorld(true);
  const rail = new THREE.Box3().setFromObject(scene.getObjectByName("rail0")!);
  const lift = 0.19 - rail.max.y;
  const sled = new THREE.Box3(), craft = new THREE.Box3();
  scene.traverse((m) => {
    if (!(m instanceof THREE.Mesh) || m.userData.assembly === "track") return;
    (m.userData.assembly === "sled" ? sled : craft).expandByObject(m, true);
  });
  close(sled.min.y + lift, 0.19, 0.001);
  assert(craft.min.y + lift > 0.19 && craft.min.y + lift < 0.5);
  const sample = new THREE.Vector3();
  const clearance = (q: THREE.Vector3) => {
    const h = surface(q.x, q.z);
    assert(h !== undefined, `Missing surface at ${q.x},${q.z}`);
    return q.y - h;
  };
  // Sample the underside of the stowed craft and the sled's bounding boxes,
  // including their corners and midpoints, at 0.5 m stations along the rail.
  let minRail = Infinity;
  for (let s = 0; s <= stations[stations.length - 1]; s += 0.5) {
    site.trackAt(s, p, up, forward);
    side.crossVectors(forward, up).normalize();
    for (const b of s <= TRACK ? [sled, craft] : [sled]) {
      for (const x of [b.min.x, 0, b.max.x]) for (const z of [b.min.z, 0, b.max.z]) {
        sample.copy(p).addScaledVector(up, lift + b.min.y).addScaledVector(forward, x).addScaledVector(side, z);
        minRail = Math.min(minRail, clearance(sample));
      }
    }
  }
  assert(minRail > 0.12, `Terrain intersects the rail envelope (${minRail} m)`);
  // Over the first 40 m the local tangent approximates the scene's arc to
  // sub-millimetre accuracy. Compare the HUD surface lookup
  // to independent triangle raycasts at the original 17 regression points.
  let minCentre = Infinity, minCraft = Infinity;
  side.crossVectors(site.exitFwd, site.exitUp).normalize();
  const down = new THREE.Vector3(0, -1, 0);
  for (let i = 0; i <= 160; i++) {
    p.copy(site.exitPos).addScaledVector(site.exitUp, lift).addScaledVector(site.exitFwd, i / 4);
    const centre = clearance(p);
    minCentre = Math.min(minCentre, centre);
    if (i % 10 === 0) {
      const hit = new THREE.Raycaster(p.clone().addScaledVector(down, -20), down).intersectObject(ground)[0];
      close(centre, hit.distance - 20, 0.001);
    }
    for (const x of [craft.min.x, 0, craft.max.x]) for (const z of [craft.min.z, 0, craft.max.z]) {
      sample.copy(p).addScaledVector(site.exitUp, craft.min.y).addScaledVector(site.exitFwd, x).addScaledVector(side, z);
      minCraft = Math.min(minCraft, clearance(sample));
    }
  }
  assert(minCraft > 0.20 && minCentre > 0.7, "Exit blocked");
  console.log(`Minimum terrain clearances in metres. Rail envelope ${minRail.toFixed(3)}, exit centre ${minCentre.toFixed(3)}, stowed relay ${minCraft.toFixed(3)}.`);
}

void check();
