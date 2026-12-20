// Run from frontend with npx tsx scripts/guided/check.ts. No network or GPU.
import assert from 'node:assert/strict';
import { existsSync, readFileSync, statSync } from 'node:fs';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { flightId } from '../../app/missions/guided/ids';
import { chapterAt, type Film } from '../../app/missions/guided/timeline';
import { cassini } from '../../app/missions/cassini/timeline';
import { voyager } from '../../app/missions/voyager/timeline';
import { apollo, radio } from '../../app/missions/apollo11/timeline';
import { artemis } from '../../app/missions/artemis2/timeline';
import { splitCapsule } from '../../app/missions/guided/return';
import { stage } from '../../app/missions/apollo11/launch';

assert.equal(flightId('Voyager'), 'voyager1');
assert.equal(flightId('Voyager 2'), 'voyager2');
assert.equal(flightId('Apollo 11'), 'apollo11');
assert.equal(flightId('Orion'), 'artemis2');
assert.equal(flightId('Artemis II'), 'artemis2');
assert.equal(flightId('launch off'), undefined);
assert.equal(flightId('Apollo 13'), undefined);
assert.equal(flightId('__proto__'), undefined);
assert(statSync('public' + radio.src).size < 220000);

const movies: Record<string, (a: number, b: number) => Film> = {
  cassini, voyager1: voyager.bind(null, true), voyager2: voyager.bind(null, false), apollo11: apollo, artemis2: artemis,
};
for (const [id, script] of Object.entries(movies)) {
  const { points } = JSON.parse(readFileSync('public/missions/' + id + '.json', 'utf8'));
  const first = points[0][0], last = points[points.length - 1][0];
  const { clock, duration, chapters } = script(first, last);
  const date = (t: number) => new Date(Math.round((clock.date(t) - 2440587.5) * 86400000)).toISOString();
  assert.equal(chapters[0].at, 0);
  let prev = -1;
  for (const ch of chapters) {
    assert(ch.at > prev && ch.at < duration, ch.name);
    assert.equal(chapterAt(chapters, ch.at), ch);
    assert(!(ch.shot && ch.photo));
    for (const file of [ch.photo?.src, ch.photo?.video]) if (file) assert(existsSync('public' + file), file);
    prev = ch.at;
  }
  prev = -1;
  for (let i = 0; i <= duration * 60; i++) {
    const t = i / 60, jd = clock.date(t);
    assert(jd > prev, id + ' at ' + t);
    assert(Math.abs(t - clock.seconds(jd)) < 0.0001, 'Date seek at ' + t);
    const ch = chapterAt(chapters, t);
    if (!ch.shot && !ch.photo) assert(jd >= first && jd <= last, 'Path outside data');
    prev = jd;
  }
  assert.equal(clock.seconds(first - 1), 0);
  assert.equal(clock.seconds(last + 1), duration);
  if (id === 'apollo11') {
    assert.equal(date(0), '1969-07-16T13:32:00.000Z');
    assert.equal(clock.date(63), 2440423.3456);
    assert.equal(clock.date(80), 2440424.24584);
    assert.equal(clock.date(duration), last);
    assert.equal(radio.start + 516 - 495, 63);
  } else if (id === 'artemis2') {
    assert.equal(clock.date(5), first);
    assert.equal(clock.date(73), last);
    assert.equal(date(44), '2026-04-06T22:41:37.410Z');
    assert.equal(date(49), '2026-04-06T23:00:00.000Z');
    assert.equal(date(89), '2026-04-11T00:07:00.000Z');
  } else {
    assert.equal(clock.date(0), first);
    assert.equal(clock.date(duration), last);
    if (id === 'voyager1') assert.equal(date(56), '1990-02-14T04:48:00.000Z');
    if (id === 'voyager2') assert.equal(date(78), '2018-11-05T00:00:00.000Z');
  }
  console.log(id, duration + 's, ' + chapters.length + ' chapters, reversible at 60 Hz');
}

function geometry(root: THREE.Object3D) {
  root.updateWorldMatrix(true, true);
  let calls = 0, triangles = 0;
  root.traverse(n => {
    if (!(n instanceof THREE.Mesh)) return;
    calls++;
    triangles += (n.geometry.index?.count ?? n.geometry.attributes.position.count) / 3;
  });
  return { calls, triangles, box: new THREE.Box3().setFromObject(root, true) };
}

async function check(id: string) {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  loader.register(() => ({ name: 'NoImages', loadMaterial: async () => new THREE.MeshBasicMaterial() }));
  const bytes = Uint8Array.from(readFileSync('public/models/' + id + '.glb'));
  const {scene} = await loader.parseAsync(bytes.buffer, '');
  const before = geometry(scene);
  if (id === 'saturn-v') {
    const { first, upper } = stage(scene);
    const booster = geometry(first).box;
    assert(Math.abs(before.box.max.y - 110.65) < 0.4);
    assert(Math.abs(booster.max.y - 42.66) < 0.5);
    assert(Math.abs(geometry(upper).box.min.y - 42.40) < 0.55);
  } else {
    const orion = id === 'orion';
    const { cm, sm, wings, shield } = splitCapsule(scene, orion);
    const cabin = geometry(cm).box;
    assert(Math.abs(shield - (orion ? 4.8 : 7.18)) < 0.1);
    assert(Math.abs(cabin.min.y) < 1e-4);
    assert(Math.abs(cabin.max.y - 3.4) < 0.18);
    assert(geometry(sm).box.max.y < 1);
    assert.equal(wings.length, orion ? 4 : 0);
    for (const wing of wings) assert(Math.abs(wing.axis.length() - 1) < 1e-6);
    before.box.translate(new THREE.Vector3(0, -shield, 0));
  }
  const after = geometry(scene);
  assert.equal(after.triangles, before.triangles);
  assert(before.box.min.distanceTo(after.box.min) < 1e-4);
  assert(before.box.max.distanceTo(after.box.max) < 1e-4);
  assert(after.calls < 80, 'Unbatched parts');
  console.log(id, after.triangles, 'triangles, draws', before.calls, '→', after.calls);
}
async function main() {
  for (const id of ['orion', 'columbia', 'saturn-v']) await check(id);
}
void main();
