// From frontend, run "npx tsx scripts/cassini/check.ts" after changing the
// exported spacecraft or the flight. No browser or network access required.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { chapterAt, chapters, duration, timeline } from '../../app/missions/cassini/timeline';
import { splitProbe } from '../../app/missions/cassini/orbiter';
import { batchRigidParts } from '../../app/missions/cassini/batch';

const {points} = JSON.parse(readFileSync('public/missions/cassini.json', 'utf8'));
const first = points[0][0], last = points[points.length - 1][0];
const clock = timeline(first, last);
assert.equal(clock.date(0), first);
assert.equal(clock.date(duration), last);
let prev = first - 1;
for (let i = 0; i <= duration * 60; i++) {
  const t = i / 60;
  const date = clock.date(t);
  assert(date > prev);
  assert(Math.abs(clock.seconds(date) - t) < 1e-4);
  prev = date;
}
for (const chapter of chapters) assert.equal(chapterAt(chapter.at), chapter);
const utc = (t: number) => new Date(Math.round((clock.date(t) - 2440587.5) * 86400000)).toISOString();
assert.equal(utc(27), '2004-12-25T02:00:00.000Z');
assert.equal(utc(54), '2005-01-14T11:38:11.000Z');

async function model(name: string) {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  loader.register(() => ({ name: 'NoImages', loadMaterial: async () => new THREE.MeshBasicMaterial() }));
  const data = Uint8Array.from(readFileSync('public/models/' + name + '.glb'));
  return (await loader.parseAsync(data.buffer, '')).scene;
}
function count(root: THREE.Object3D) {
  let triangles = 0, draws = 0;
  root.traverse(m => {
    if (!(m instanceof THREE.Mesh)) return;
    triangles += (m.geometry.index?.count ?? m.geometry.attributes.position.count) / 3;
    draws++;
  });
  return {triangles, draws};
}
async function check() {
  const craft = await model('cassini');
  const source = await model('huygens');
  const before = count(craft);
  const bounds = (g: THREE.Object3D) => new THREE.Box3().setFromObject(g, true);
  const mounted = bounds(craft);
  const {probe, lander} = splitProbe(craft);
  assert.equal(lander.children.length, source.children.length);
  for (const part of source.children) {
    const installed = lander.getObjectByName(part.name);
    assert(installed, part.name);
    part.updateMatrix();
    installed.updateMatrix();
    part.matrix.elements.forEach((v, i) => assert(Math.abs(v - installed.matrix.elements[i]) < 1e-5, part.name));
  }
  batchRigidParts(craft);
  batchRigidParts(probe);
  const after = count(craft);
  assert.equal(after.triangles, before.triangles);
  assert(after.draws < before.draws / 5);
  assert(mounted.min.distanceTo(bounds(craft).min) < 1e-4);
  assert(mounted.max.distanceTo(bounds(craft).max) < 1e-4);
  console.log(`${points.length} samples, ${lander.children.length} probe parts, ${after.triangles} triangles. Spacecraft batches ${before.draws} -> ${after.draws}.`);
}
void check();
