import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { reflectionRig } from '../../models/reflectionRig';
import { batchRigidParts } from '../cassini/batch';
import { createPlanet, type Planet } from './planets';
import { sky } from './sky';

const { lerp, smoothstep } = THREE.MathUtils;
const vector = () => new THREE.Vector3();
const up = new THREE.Vector3(0, 1, 0);

// The GLB is in metres. Its dish faces +Y, the record and optical barrels
// face +X, and the instrument boom runs along -Z. Keep the platform rigid
// around the post where the boom meets it. The slew angles are illustrative.
// https://science.nasa.gov/mission/voyager/spacecraft/
// frontend/scripts/blender/refs/voyager/sources/pds_insthost.txt, “Scan Platform”
function prepare(craft: THREE.Group) {
  const record = craft.getObjectByName('golden_record')!.position.clone();
  const platform = new THREE.Group();
  platform.position.copy(craft.getObjectByName('scan_post')!.position);
  platform.position.y = craft.getObjectByName('science_boom')!.position.y;
  craft.add(platform);
  for (const part of [...craft.children]) {
    if (part.name.startsWith('scan_')) platform.attach(part);
  }
  batchRigidParts(craft);
  batchRigidParts(platform);
  return { platform, record };
}

function release(scene: THREE.Object3D, textures: Set<THREE.Texture>) {
  const materials = new Set<THREE.Material>();
  scene.traverse(obj => {
    if (!(obj instanceof THREE.Mesh || obj instanceof THREE.Points)) return;
    obj.geometry.dispose();
    for (const material of [obj.material].flat()) materials.add(material);
  });
  for (const mat of materials) {
    for (const value of Object.values(mat)) if (value instanceof THREE.Texture) textures.add(value);
    mat.dispose();
  }
  for (const texture of textures) {
    texture.image?.close?.();
    texture.dispose();
  }
}

// These are cutaways in a local camera frame, separate from the path drawn
// by SolarSystem. Planet angles, phase, apparent size and time are art-directed.
// Only the second twin continues past Saturn to the two ice giants.
// https://science.nasa.gov/mission/voyager/voyager-1/
// https://science.nasa.gov/mission/voyager/voyager-2/
export async function loadVoyager(renderer: THREE.WebGLRenderer, signal: AbortSignal, id: 'voyager1' | 'voyager2') {
  const second = id === 'voyager2';
  const moon: Planet = second ? 'europa' : 'io';
  const response = await fetch('/models/voyager.glb', { signal });
  if (!response.ok) throw new Error('Voyager unavailable');
  const { scene: craft } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
    .parseAsync(await response.arrayBuffer(), '/models/');

  const scene = new THREE.Scene();
  scene.add(craft);
  const maps = new Set<THREE.Texture>();
  const planets = new Map<Planet, ReturnType<typeof createPlanet>>();
  let env: ReturnType<typeof reflectionRig> | undefined;
  function dispose() {
    release(scene, maps);
    env?.dispose();
  }
  try {
    signal.throwIfAborted();
    // Wait for this flight's maps before the first draw. A paused seek into
    // any chapter can then be painted exactly once, even on slow connections.
    const loading: Promise<void>[] = [];
    const loader = new THREE.ImageLoader();
    const map = (url: string) => {
      const texture = new THREE.Texture();
      loading.push(loader.loadAsync(url).then(image => {
        texture.image = image;
        texture.needsUpdate = true;
      }));
      texture.colorSpace = THREE.SRGBColorSpace;
      maps.add(texture);
      return texture;
    };
    const destinations: Planet[] = ['jupiter', 'saturn', moon];
    if (second) destinations.push('uranus', 'neptune');
    for (const name of destinations) {
      const planet = createPlanet(name, map);
      planets.set(name, planet);
      scene.add(planet.body);
    }
    await Promise.all(loading);
    signal.throwIfAborted();
    env = reflectionRig(renderer);
    scene.environment = env.texture;
  } catch (error) {
    dispose();
    throw error;
  }

  const { platform, record } = prepare(craft);
  const { stars, sun } = sky();
  const key = new THREE.DirectionalLight(0xffeed6, 2.9);
  const rim = new THREE.DirectionalLight(0x9fcaff, 3.1);
  const camera = new THREE.PerspectiveCamera(34, 1, .035, 1800);
  scene.add(stars, sun, key, rim, new THREE.HemisphereLight(0xbddeff, 0x725137, .36));
  scene.background = new THREE.Color(0x02040a);

  const x = vector(), z = vector(), aim = vector(), local = vector();
  const rotation = new THREE.Matrix4();
  const inverse = new THREE.Quaternion();
  const tan = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));

  function render(t: number) {
    const { clientWidth: w, clientHeight: h } = renderer.domElement;
    if (!w || !h) return;
    const top = Math.min(.10 * h, 50);
    const bottom = Math.min(.38 * h, h < 390 ? 100 : w < 480 ? 174 : 148);
    const frame = h - top - bottom;
    const aspect = w / frame;
    const width = Math.min(aspect, 1.82);
    camera.setViewOffset(w, frame, 0, -top, w, h);

    // Compose against the unobstructed portion of the canvas. Keep rendering
    // into the overscan underneath the captions, including on narrow phones.
    function place(distance: number, offsetX: number, offsetY: number) {
      camera.position.z = distance / Math.min(1, aspect);
      const height = tan * camera.position.z;
      craft.position.set(offsetX * width * height, offsetY * height, 0);
    }

    // A complete pose for every sample, even when scrubbing backwards.
    for (const { body } of planets.values()) body.visible = false;
    stars.rotation.z = .14 - .003 * t;
    sun.visible = false;
    scene.environmentIntensity = .9;
    key.position.set(-.45, .78, .46);
    key.intensity = 3.1;
    rim.position.set(.7, .16, -.64);
    rim.intensity = 3.6;
    platform.rotation.set(0, 0, 0);
    const end = second ? 78 : 62;
    if (t < 19) {
      // Start at the engraved cover, then swing over the rim of the dish.
      const u = smoothstep(t, 9, 19);
      const pull = smoothstep(t, 11, 19);
      const turn = smoothstep(t, 13, 19);
      craft.rotation.set(-.03 + .69 * turn, -1.81 + .84 * u, -.12 + .53 * u, 'ZXY');
      place(.60 + .23 * u + 16.6 * pull * pull, -.04 * u, -.04 * u);
      craft.position.addScaledVector(local.copy(record).applyQuaternion(craft.quaternion), turn - 1);
      key.position.set(.18 - .43 * u, .84, 1);
      key.intensity = 1.6 + 1.6 * turn;
      scene.environmentIntensity = 1.11 - .21 * turn;
    } else if (t >= end) {
      // Looking back toward home. Keep the high-gain antenna trained on
      // the dwindling solar glare as the twins leave in opposite directions.
      const u = smoothstep(t, end, end + 13);
      const side = second ? -1 : 1;
      place(10 + 16 * u + 54 * u * u, side * lerp(-.12, .19, u), side * lerp(-.10, .14, u));
      const height = tan * (camera.position.z + 620);
      sun.visible = true;
      sun.scale.setScalar(height * lerp(.78, .22, u));
      sun.position.set(side * width * height * lerp(.24, -.14, u), side * height * lerp(.19, -.09, u), -620);
      key.position.subVectors(sun.position, craft.position).normalize();
      craft.quaternion.setFromUnitVectors(up, key.position);
      craft.rotateY(1.18 + .58 * u);
      scene.environmentIntensity = lerp(.65, .27, u);
      rim.position.set(-.8, .3, .26);
      rim.intensity = lerp(1.6, .65, u);
    } else if (!second && t >= 48) {
      // The last imaging sequence. Orbit the end of the science boom while
      // its instruments slew back toward the Earth's direction (+Y).
      const u = smoothstep(t, 48, 56);
      craft.rotation.set(.12 + .85 * u, -1.88 + .79 * u, .23 - .35 * u, 'ZXY');
      platform.rotation.set(0, -.29 * (1 - u), .12 + 1.36 * u, 'YZX');
      place(4.65 - 2.05 * u, .08 * (1 - u), .06);
      craft.position.sub(local.copy(platform.position).applyQuaternion(craft.quaternion));
      key.position.set(.28 + .54 * u, .88, .76);
    } else {
      const name = t < 33 ? 'jupiter' : t < 48 ? 'saturn' : t < 63 ? 'uranus' : 'neptune';
      const planet = planets.get(name)!;
      const body = planet.body;
      body.visible = true;
      const u = name === 'jupiter' ? smoothstep(t, 19, 28) : name === 'saturn' ? smoothstep(t, 33, 43)
        : name === 'uranus' ? smoothstep(t, 48, 58) : smoothstep(t, 63, 73);
      const side = second ? -1 : 1;
      const height = tan * 395;
      let turn = 0;
      if (name === 'jupiter') {
        place(13 + 8 * u, -.19 * side, .07 - .13 * u);
        body.position.set(side * width * height * (.26 - .11 * u), height * (.03 + .18 * u), -375);
        body.scale.setScalar(height * (.31 + .37 * u));
        body.rotation.set(.04, 0, -.15 * side, 'ZXY');
        // The Red Spot is at u ≈ .37 in the site's Jupiter map.
        turn = second ? .27 - .17 * u : -.015 + .2 * u;
        key.position.set(-.67 * side, .58, 1.02 - .71 * u);
        // Keep the moon's size relative to Jupiter. Bring its foreground
        // passage close to the lens, for parallax into the archival cut.
        const satellite = planets.get(moon)!;
        satellite.body.visible = true;
        satellite.body.scale.setScalar(body.scale.x * (second ? 1562.6 : 1829.4) / 71492);
        const depth = 108 - 43 * u;
        const field = tan * (camera.position.z + depth);
        satellite.body.position.set(width * field * (second ? -.4 + .41 * u : .39 - .33 * u),
          field * (second ? .14 - .28 * u : .16 + .06 * u), -depth);
        satellite.illuminate(camera, key, .22 + .16 * u);
      } else if (name === 'saturn') {
        place(21 - 7 * u, side * (.23 - .13 * u), -.11 + .23 * u);
        body.position.set(-side * width * height * (.13 + .14 * u), height * (.1 - .17 * u), -375);
        body.scale.setScalar(height * (.24 + .19 * u));
        body.rotation.set(second ? -.18 + .51 * u : .36 - .19 * u, 0, side * (-.28 + .13 * u), 'ZXY');
        key.position.set(.92 * side, .27, second ? 1.14 - .85 * u : .53 - .98 * u);
      } else if (name === 'uranus') {
        place(14 + 13 * u, -.22 + .09 * u, .12 - .26 * u);
        body.position.set(width * height * .17, height * (.04 - .11 * u), -375);
        body.scale.setScalar(height * (.36 - .14 * u));
        body.rotation.set(.71 + .53 * u, 0, .88, 'ZXY');
        key.position.set(-.66, .48, .82 - .48 * u);
      } else {
        place(22 - 9 * u, .15 - .20 * u, .09 + .02 * u);
        body.position.set(-width * height * (.26 - .32 * u), -height * (.06 + .92 * u), -375);
        body.scale.setScalar(height * (.37 + .84 * u));
        body.rotation.set(-.23 + .38 * u, 0, .26 - .42 * u, 'ZXY');
        // The dark cloud feature is near u=.56 on this map.
        turn = .24 + .15 * u;
        key.position.set(.76 - .95 * u, .81, .36 - .32 * u);
      }

      planet.illuminate(camera, key, turn);
      // Earth lies close to the Sun in the outer-planet sky. Hold the dish
      // sunward while the platform independently tracks the encounter.
      const y = key.position.normalize();
      aim.subVectors(body.position, craft.position).normalize();
      z.crossVectors(aim, y).normalize();
      x.crossVectors(y, z);
      craft.quaternion.setFromRotationMatrix(rotation.makeBasis(x, y, z));
      craft.rotateY((u - .5) * .65);
      local.copy(aim).applyQuaternion(inverse.copy(craft.quaternion).invert());
      platform.rotation.set(0, -Math.atan2(local.z, local.x), Math.asin(local.y), 'YZX');
      rim.position.set(-y.x, -.45, .63);
    }
    renderer.render(scene, camera);
  }
  return { render, dispose };
}
