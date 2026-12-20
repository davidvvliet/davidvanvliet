// Run from frontend with npx tsx scripts/guided/sky.ts. Independent of WebGL.
// Star records themselves are audited by scripts/stars.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { buildSky, skyDirection } from '../../app/components/starField';
import { STARS } from '../../app/components/solarSystemData';

assert.equal(STARS.filter(star => star.magnitude <= 4.59).length, 1011);
assert.equal(STARS.length, 1025);
const V = THREE.Vector3;
const e = THREE.MathUtils.degToRad(23.43929111111111);
const x = skyDirection(0, 0), y = skyDirection(90, 0), z = skyDirection(0, 90);
assert(x.distanceTo(new V(1, 0, 0)) < 1e-13);
assert(z.distanceTo(new V(0, 1, 0).applyAxisAngle(x, -e)) < 1e-13);
assert(x.clone().cross(y).distanceTo(z) < 1e-13);
assert(skyDirection(90, 23.43929111111111).distanceTo(new V(0, 0, -1)) < 1e-13);
assert(skyDirection(270, 66.56070888888889).distanceTo(new V(0, 1, 0)) < 1e-13);

const viewport = { clientWidth: 800, clientHeight: 640,
  getBoundingClientRect: () => ({ width: 800, height: 640, left: 90, top: 70 }) } as HTMLElement;
const camera = new THREE.PerspectiveCamera(50, 1.25, .1, 2e8);
const dir = new V(), normal = new V(), basis = new V(1, 0, 0);
for (const radius of [50000, 8000000]) {
  const sky = buildSky(radius, new THREE.Texture());
  sky.resize(viewport);
  const attr = sky.mesh.geometry.getAttribute('star');
  assert.equal(attr.count, STARS.length);
  assert.equal(sky.byName.size, STARS.length);
  let maxArcsec = 0;
  camera.position.set(radius / 4, -radius / 16, radius / 3);
  for (let i = 0; i < STARS.length; i++) {
    const s = STARS[i];
    // Compare the actual Float32 billboard buffer with a spherical-coordinate
    // construction in the equatorial frame followed by an axis rotation.
    const theta = Math.PI / 2 + THREE.MathUtils.degToRad(s.raDeg);
    normal.setFromSphericalCoords(1, Math.PI / 2 - THREE.MathUtils.degToRad(s.decDeg), theta).applyAxisAngle(basis, -e);
    dir.fromBufferAttribute(attr, i).normalize();
    maxArcsec = Math.max(maxArcsec, dir.distanceTo(normal) * 206264.806);
    assert(attr.getW(i) >= 4, s.name);
    camera.lookAt(normal.clone().multiplyScalar(radius).add(camera.position));
    assert.equal(sky.pick(camera, viewport, 490, 390, 5)?.name, s.name, 'Picking ' + s.name);
  }
  assert(maxArcsec < .02);
  sky.mesh.visible = false;
  assert.equal(sky.pick(camera, viewport, 490, 390, 5), null);
  sky.dispose();
  console.log(radius, STARS.length, 'rendered and picked, worst projection error', maxArcsec.toFixed(4), 'arcsec');
}
