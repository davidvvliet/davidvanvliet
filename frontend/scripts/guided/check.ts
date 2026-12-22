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
import { stageSLS } from '../../app/missions/artemis2/launch';
import { artemis, launchPhoto } from '../../app/missions/artemis2/timeline';
import { splitCapsule } from '../../app/missions/guided/return';
import { stage } from '../../app/missions/apollo11/launch';

assert.equal(flightId('Voyager'), 'voyager1');
assert.equal(flightId('Voyager 2'), 'voyager2');
assert.equal(flightId('Apollo 11'), 'apollo11');
assert.equal(flightId('Orion'), 'artemis2');
assert.equal(flightId('Artemis II'), 'artemis2');
assert.equal(flightId('SLS'), 'artemis2');
assert.equal(flightId('Space Launch System'), 'artemis2');
assert(existsSync('public' + launchPhoto.src));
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
    assert.equal(date(4), '2026-04-01T22:35:00.000Z');
    assert.equal(date(14.5), '2026-04-01T22:37:09.000Z');
    assert.equal(date(20.5), '2026-04-01T22:38:13.000Z');
    assert.equal(date(25), '2026-04-01T22:43:02.000Z');
    assert.equal(date(26), '2026-04-01T22:43:14.000Z');
    assert.equal(chapterAt(chapters, 29.75).guest, undefined);
    assert.equal(chapterAt(chapters, 30).guest, 'orion');
    assert.equal(chapterAt(chapters, 40).shot, 'orion');
    assert.equal(clock.date(35), first);
    assert.equal(clock.date(108), last);
    assert.equal(date(79), '2026-04-06T22:41:37.410Z');
    assert.equal(date(84), '2026-04-06T23:00:00.000Z');
    assert.equal(date(124), '2026-04-11T00:07:00.000Z');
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
  if (id === 'sls') {
    // The four flight bells share one mesh and stay aligned with the
    // exhaust origins in artemis2/launch.ts after meshopt recentres them.
    const bells = scene.children.filter(o => /^rs25_[0-3]$/.test(o.name));
    assert.equal(bells.length, 4);
    const centres = new Set<string>();
    for (const part of bells) {
      assert(part instanceof THREE.Mesh && part.userData.assembly === 'core');
      assert.equal(part.geometry, (bells[0] as THREE.Mesh).geometry);
      const box = geometry(part).box;
      const { x, z } = box.getCenter(new THREE.Vector3());
      assert(Math.abs(box.min.y - .83) < .001);
      assert(Math.abs(Math.abs(x) - 2.05) < .001 && Math.abs(Math.abs(z) - 2.05) < .001);
      centres.add([Math.sign(x), Math.sign(z)].join(','));
    }
    assert.equal(centres.size, 4);
    assert(bytes.length < 450_000 && statSync('public/models/grid/sls.glb').size < 141_000);
    const { solids, panels, core, las, icps, orion, pose } = stageSLS(scene);
    assert(geometry(scene).calls <= 47, 'SLS batching regression');
    assert(Math.abs(before.box.max.y - 98.27) < .04);
    assert.equal(scene.children.length, 9);
    for (const solid of solids) assert(Math.abs(geometry(solid).box.max.y - 53.9) < .04);
    assert(Math.abs(geometry(core).box.max.y - 73.81) < .2);
    assert(Math.abs(geometry(icps).box.min.y - 65.45) < .2);
    pose(15.5);
    const left = geometry(solids[0]).box, right = geometry(solids[1]).box;
    const tank = geometry(core).box;
    assert(left.max.x < tank.min.x && right.min.x > tank.max.x);
    pose(20.5);
    for (const panel of panels) assert(!geometry(panel).box.intersectsBox(geometry(orion).box));
    pose(21.5);
    assert(geometry(las).box.min.y > geometry(orion).box.max.y);
    pose(27.5);
    assert(geometry(core).box.max.y < geometry(icps).box.min.y);
    pose(38);
    assert(geometry(orion).box.min.y > geometry(icps).box.max.y);
    pose(0);
    assert(scene.children.every(part => part.visible));
  } else if (id === 'saturn-v') {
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
  for (const id of ['orion', 'columbia', 'saturn-v', 'sls']) await check(id);
}
void main();
