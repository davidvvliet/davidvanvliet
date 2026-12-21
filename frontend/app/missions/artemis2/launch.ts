import * as THREE from 'three';
import { batch, frame, release, spacecraft, type Maps } from '../guided/space';
import { exhaust, noiseTile, sky, steam } from './atmosphere';
import { pad } from './pad';

const { smoothstep: ease, lerp: mix } = THREE.MathUtils;
const field = 2 * Math.tan(35 * Math.PI / 360);
const panelAngles = [0, 2 * Math.PI / 3, -2 * Math.PI / 3];

// Metres in the Blender export frame, +Y along the thrust axis. See
// scripts/blender/specs/sls.json for dimensions and estimated stations.
// Bake once about each assembly's centre, preserving all nine rigid bodies.
export function stageSLS(model: THREE.Group) {
  const parts = [...model.children];
  const used = new Set<THREE.Object3D>();
  function group(name: string, x = 0, y = 0, z = 0) {
    const g = new THREE.Group();
    g.position.set(x, y, z);
    model.add(g);
    for (const part of parts) if (part.userData.assembly === name) {
      g.attach(part);
      used.add(part);
    }
    if (!g.children.length) throw new Error('Missing SLS assembly ' + name);
    batch(g);
    return g;
  }
  const core = group('core');
  const icps = group('icps');
  const orion = group('orion');
  const las = group('las', 0, 89);
  const solids = [group('srb_l', -6.2, 27), group('srb_r', 6.2, 27)];
  const panels = ['panel_a','panel_b','panel_c'].map((name, i) =>
    group(name, 2 * Math.sin(panelAngles[i]), 81.1, 2 * Math.cos(panelAngles[i])));
  if (used.size !== parts.length) throw new Error('Unknown SLS assembly');

  // Absolute poses let playback, chapter jumps and reverse seeks use the same
  // code. Release velocities and compressed distances are illustrative.
  function pose(t: number) {
    const split = Math.max(0, t - 14.5);
    solids.forEach((s, i) => {
      const side = i ? 1 : -1;
      s.visible = t < 19;
      s.position.set(side * (6.2 + split * 4.55), 27 - split * (1.9 + 3.55 * split), -.63 * split);
      s.rotation.set(.055 * split, 0, -side * .093 * split);
    });
    const petals = Math.max(0, t - 19);
    panels.forEach((p, i) => {
      const a = panelAngles[i];
      const r = 2 + petals * 4.75;
      p.visible = t < 24;
      p.position.set(r * Math.sin(a), 81.1 - petals * (.55 + .63 * petals), r * Math.cos(a));
      p.rotation.set(.92 * petals * Math.cos(a), -.2 * petals, -.92 * petals * Math.sin(a));
    });
    const abort = Math.max(0, t - 20.5);
    las.visible = t < 24;
    las.position.set(-1.9 * abort ** 2, 89 + 6 * abort + 4.8 * abort ** 2, 0);
    las.rotation.z = .16 * abort;
    core.visible = t < 30;
    const drift = Math.max(0, t - 26);
    core.position.y = -8.3 * drift;
    core.rotation.z = -.031 * Math.max(0, drift - 1.15);
    orion.position.y = 3.8 * Math.max(0, t - 35.5);
  }
  return { core, icps, orion, las, panels, solids, pose };
}

export async function loadSLS(renderer: THREE.WebGLRenderer, signal: AbortSignal, maps: Maps) {
  const craft = await spacecraft('sls', signal);
  const { core, icps, orion, las, solids, pose } = stageSLS(craft);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, .1, 2400);
  scene.environment = maps.environment(renderer);
  const tile = noiseTile();
  const complex = pad(), air = sky(tile), cloud = steam(tile);
  const solid = exhaust(tile, true), main = exhaust(tile, false);
  const jettison = exhaust(tile, true), upper = exhaust(tile, false);
  const kick = exhaust(tile, true);
  solids.forEach((s, i) => {
    s.add(solid.nozzle(0, -27, 0, 1.82, 112));
    // One short plume for each cluster of four separation motors on the
    // nose and aft skirt (Artemis II Reference Guide, Booster Separation Motors).
    const inward = i ? -1 : 1;
    for (const y of [-24.25, 22.86]) {
      const puff = kick.nozzle(inward * (y < 0 ? 2.23 : 1.63), y, 0, .33, 4.75);
      puff.rotation.z = inward * (y < 0 ? 1.19 : 1.89);
      s.add(puff);
    }
  });
  for (const x of [-1, 1]) for (const z of [-1, 1]) {
    core.add(main.nozzle(x * 2.05, .83, z * 2.05, 1.16, 36));
    const jet = jettison.nozzle(x * .346, 5.15, z * .346, .148, 5.5);
    jet.quaternion.setFromAxisAngle(new THREE.Vector3(-z, 0, x).normalize(), .45);
    las.add(jet);
  }
  icps.add(upper.nozzle(0, 65.45, 0, 1.03, 19));
  const fire = new THREE.PointLight(0xff934b, 0, 44, 1.65);
  fire.position.y = -3;
  core.add(fire);
  const sun = new THREE.DirectionalLight(0xffe2bb, 3.2);
  const rim = new THREE.DirectionalLight(0xadcfff, 1.32);
  const fill = new THREE.HemisphereLight(0xbad5ff, 0xba8e6c, 1.2);
  rim.position.set(6, 2, -4);
  scene.add(air.sheet, complex.group, cloud.obj, craft, sun, rim, fill);
  const pivot = new THREE.Vector3();

  function render(t: number, visitor?: THREE.Group) {
    const aspect = frame(renderer, camera);
    const fit = Math.max(1, 1.05 / aspect);
    // Keep the horizon above the console in short, narrow mission windows.
    const horizon = renderer.domElement.clientWidth < 480 ? .125 : 0;
    pose(t);
    const ignition = ease(t, 1.5, 3.6);
    const thrust = ease(t, 3.98, 4.21) * (1 - ease(t, 13.74, 14.5));
    solid.update(t, thrust);
    kick.update(t, ease(t, 14.5, 14.6) * (1 - ease(t, 14.92, 15.35)));
    main.update(t, ignition * (1 - ease(t, 24.72, 25)));
    jettison.update(t, ease(t, 20.48, 20.63) * (1 - ease(t, 21.45, 22)));
    upper.update(t, ease(t, 30, 30.36) * (1 - ease(t, 33.25, 33.75)));
    fire.intensity = 1150 * thrust + 115 * ignition * (1 - ease(t, 4, 5));
    const ground = t < 10;
    complex.group.visible = ground;
    cloud.obj.visible = ground && t > 2.35;
    fill.intensity = ground ? 1.14 : .41;
    scene.environmentIntensity = ground ? .63 : .76;
    sun.position.set(ground ? -3.3 : -5, ground ? 2.1 : 4, 4);
    sun.intensity = ground ? 3.45 : 3.8;
    orion.visible = !visitor;

    // In flight the camera tracks a station on the vehicle. Relative depth
    // stays near the origin even during the close-ups of the two separations.
    function track(size: number, station: number, pitch: number, yaw: number, roll: number, y = .015) {
      camera.position.setScalar(0);
      camera.quaternion.identity();
      craft.rotation.set(pitch, yaw, roll, 'ZXY');
      pivot.set(0, station, 0).applyQuaternion(craft.quaternion);
      craft.position.set(0, size * y, -size / field).sub(pivot);
    }
    if (ground) {
      const seconds = t - 4;
      complex.update(seconds);
      cloud.update(seconds);
      const rise = 3.23 * Math.max(seconds, 0) ** 2;
      const p = ease(t, 0, 10);
      const angle = .77 - .39 * p;
      const distance = (236 - 12 * p + 95 * ease(t, 3.7, 9.75)) * Math.max(1, .78 / aspect);
      craft.position.set(0, rise, 0);
      craft.rotation.set(0, 0, 0);
      camera.position.set(distance * Math.sin(angle), 35 - 11 * p, distance * Math.cos(angle));
      camera.lookAt(0, 42 + .58 * rise, -6 + 6 * p);
      air.update(t, aspect, rise * .002, 0, -1);
    } else if (t < 19) {
      // Follow the roll programme into a broadside view of both solids.
      const p = ease(t, 10, 19), close = ease(t, 10, 14.7), wide = ease(t, 14.7, 19);
      track((178 - 49 * close + 24 * wide) * fit, 26 + 13 * close - 13 * wide,
        -.39 + .46 * p, .32 - .6 * p, -.49 - .59 * p);
      air.update(t, aspect, mix(-.24, -.08, p) + horizon, -.26 + .51 * p, .02 + .92 * p);
    } else if (t < 24) {
      const p = ease(t, 19, 24);
      track((33 + 11 * Math.sin(Math.PI * p)) * fit, 86.2 - 4.6 * p, .27 - .45 * p,
        .47 - .99 * p, -.69 - .5 * p);
      air.update(t, aspect, horizon - .12 + p * .11, -.25, .94);
    } else if (t < 25.75) {
      // Look up past the four bells as the last hydrogen flames go out.
      const p = ease(t, 24, 25.75);
      track((30 + 9 * p) * fit, 2 + 3 * p, -1.08 + .17 * p, .31 + .27 * p, -1.06);
      air.update(t, aspect, -.21, .15, .98);
    } else if (t < 30) {
      const p = ease(t, 24, 30);
      track((44 + 14 * p) * fit, 72.5 + core.position.y * .27,
        -.21 - .15 * p, -.45 + p * .59, -1.16 - p * .28);
      air.update(t, aspect, horizon - .04 - .26 * p, .35 - .42 * p, .97);
    } else {
      const p = ease(t, 30, 40), free = ease(t, 35.5, 40);
      track((39 + 16 * free) * fit, 74 + orion.position.y * .5, -.61 + 1.14 * ease(t, 32, 40),
        -.49 + .95 * p, -1.12 + .54 * p);
      air.update(t, aspect, horizon - .07 - .15 * p, -.4 + .63 * p, 1);
      // The detailed, winged Orion shares the free-flight model's GPU buffers.
      // If unavailable, keep the stowed stack model through separation.
      if (visitor) {
        visitor.position.set(0, 82.8 + orion.position.y, 0);
        craft.add(visitor);
      }
    }
    try { renderer.render(scene, camera); }
    finally { visitor?.removeFromParent(); }
  }
  return { render, dispose() { release(scene); tile.dispose(); } };
}
