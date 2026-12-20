import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { reflectionRig } from '../../models/reflectionRig';
import { batchRigidParts } from '../cassini/batch';
import { contactProbes, dust, engine } from './engines';
import { tranquility } from './terrain';

const ease = THREE.MathUtils.smoothstep;
const mix = THREE.MathUtils.lerp;
const V = THREE.Vector3;
const rad = THREE.MathUtils.degToRad;

// All cuts are illustrations in Eagle's local frame, in metres. The orbit backdrop
// is independent of the map and its heliocentric clock. Only the guided flight loads it.
async function loadModels(signal: AbortSignal) {
  const read = async (path: string) => {
    const response = await fetch(path, {signal});
    if (!response.ok) throw new Error('Apollo 11 asset unavailable: ' + path);
    return response;
  };
  const [file, moon, earth] = await Promise.all([
    read('/models/eagle.glb').then(r => r.arrayBuffer()),
    read('/moon.jpg').then(r => r.blob()),
    read('/models/aether-launch/earth.jpg').then(r => r.blob()),
  ]);
  const {scene} = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).parseAsync(file, '/models/');
  const map = async (image: Blob) => {
    const bitmap = await createImageBitmap(image, {imageOrientation: 'flipY', colorSpaceConversion: 'none'});
    const texture = new THREE.Texture(bitmap);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.needsUpdate = true;
    return texture;
  };
  let lunar: THREE.Texture | undefined;
  let terrestrial: THREE.Texture | undefined;
  try {
    signal.throwIfAborted();
    lunar = await map(moon);
    terrestrial = await map(earth);
    signal.throwIfAborted();
    return {scene, lunar, terrestrial};
  } catch (e) {
    disposeScene(scene);
    for (const tex of [lunar, terrestrial]) {
      tex?.image.close();
      tex?.dispose();
    }
    throw e;
  }
}

function disposeScene(scene: THREE.Object3D) {
  const resources = new Set<THREE.BufferGeometry | THREE.Material | THREE.Texture>();
  scene.traverse(obj => {
    if (obj instanceof THREE.InstancedMesh) obj.dispose();
    if (!(obj instanceof THREE.Mesh || obj instanceof THREE.LineSegments)) return;
    resources.add(obj.geometry);
    for (const mat of [obj.material].flat()) {
      resources.add(mat);
      for (const value of Object.values(mat)) if (value instanceof THREE.Texture) resources.add(value);
    }
  });
  for (const resource of resources) {
    if (resource instanceof THREE.Texture) resource.image?.close?.();
    resource.dispose();
  }
}

// Orbital framing inspired by Collins' inspection roll and the ascent stage over Mare Smythii.
// https://science.nasa.gov/image-article/apod-1996-july-21-the-eagle-soars/
function orbit(moonMap: THREE.Texture, earthMap: THREE.Texture) {
  const sky = new THREE.Group();
  const moon = new THREE.Mesh(new THREE.SphereGeometry(430, 160, 96),
    new THREE.MeshLambertMaterial({map: moonMap, color: 0xdddfe4}));
  const earth = new THREE.Mesh(new THREE.SphereGeometry(26, 48, 28),
    new THREE.MeshLambertMaterial({map: earthMap, color: 0xd7e9ff, emissive: 0x091324}));
  sky.add(moon, earth);
  return {
    sky,
    update(p: number, after: boolean, aspect: number) {
      const angle = rad(55 + (after ? 3 : 4 * p));
      const roll = after ? -0.06 : 0.19 - 0.34 * p;
      const offset = 570 * Math.sin(angle);
      moon.position.set(offset * Math.sin(roll), -offset * Math.cos(roll), -570 * Math.cos(angle));
      moon.rotation.set(-0.46 + (after ? 0.01 : 0.04) * p, -0.93 + (after ? -0.57 : 0.21) + 0.08 * p, roll, 'ZXY');
      earth.position.set((after ? 0.24 : 0.22 - 0.07 * p) * 1480 * Math.min(1.35, aspect),
        (after ? 0.15 : 0.183 + 0.015 * p) * 1480, -1480);
      earth.rotation.set(0.07, -1.78, 0.39);
    },
  };
}

export async function loadEagle(renderer: THREE.WebGLRenderer, signal: AbortSignal) {
  const {scene: eagle, lunar, terrestrial} = await loadModels(signal);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x010204);
  const camera = new THREE.PerspectiveCamera(36, 1, 0.05, 2800);
  const env = reflectionRig(renderer);
  scene.environment = env.texture;

  // The Blender asset is already in flight coordinates. Both stages have the same
  // origin on the footpad plane and the forward hatch faces +Z.
  const ascent = new THREE.Group(), descent = new THREE.Group();
  for (const node of [...eagle.children]) {
    const stage = node.userData.assembly === 'Ascent stage' ? ascent : descent;
    stage.add(node);
  }
  eagle.add(ascent, descent);
  const contacts = contactProbes(descent);
  for (const stage of [ascent, descent]) {
    // Untextured foil and the material's mapped siblings can share a draw call
    // once their attribute layouts agree. No authored texture coordinates change.
    for (const o of stage.children) {
      if (o instanceof THREE.Mesh && !o.geometry.attributes.uv) {
        o.geometry.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(o.geometry.attributes.position.count * 2), 2));
      }
    }
    batchRigidParts(stage);
    stage.traverse(o => { if (o instanceof THREE.Mesh) o.castShadow = o.receiveShadow = true; });
  }

  // Nozzle rim stations and radii from probes/eagle.py.
  const lower = engine(descent, 0.3429, 0.73);
  const upper = engine(ascent, 2.53, 0.388);
  const ejecta = dust(scene);
  const surface = tranquility();
  const backdrop = orbit(lunar, terrestrial);
  const sun = new THREE.DirectionalLight(0xfff4e4, 4.8);
  const rim = new THREE.DirectionalLight(0xc0d2ff, 0.3);
  rim.position.set(4, 2, -4);
  const fill = new THREE.HemisphereLight(0xd9e3ff, 0xc0afa6, 0.24);
  const shade = sun.shadow;
  shade.mapSize.setScalar(1024);
  Object.assign(shade.camera, {left: -11, right: 11, bottom: -11, top: 11, near: 0.45, far: 110});
  shade.camera.updateProjectionMatrix();
  shade.normalBias = 0.013;
  shade.bias = -0.00006;
  shade.radius = 0.9;
  sun.castShadow = true;
  scene.add(eagle, sun, sun.target, rim, fill, surface, backdrop.sky);

  const aim = new V();
  function orbital(t: number, aspect: number) {
    const after = t >= 88;
    const p = after ? ease(t, 88, 91) : ease(t, 31, 42);
    descent.visible = !after;
    contacts(2);
    lower(0, 0);
    upper(0, 0);
    ejecta(t, eagle.position, 0);
    ascent.position.setScalar(0);
    scene.environmentIntensity = 0.74;
    rim.intensity = 2.45;
    fill.intensity = 0.32;
    sun.intensity = 3.28;
    sun.target.position.setScalar(0);
    sun.position.set(-5, 6, 4);
    camera.position.setScalar(0);
    camera.quaternion.identity();
    const width = Math.min(aspect, 1.35);
    const distance = after ? mix(14.3, 10.6, p) * Math.max(1, 0.98 / aspect) :
      mix(22.4, 18.7, p) * Math.max(1, 1.10 / aspect);
    eagle.rotation.set(after ? -0.09 : -0.25 + 0.5 * p, after ? 0.72 - 0.44 * p : -0.63 + 1.21 * p,
      after ? -0.12 + 0.11 * p : 0.23 - 0.5 * p, 'ZXY');
    eagle.position.set(0, after ? -4.68 : -3.09, 0).applyEuler(eagle.rotation);
    eagle.position.x -= (after ? 0.85 : 1.3) * width;
    eagle.position.z -= distance;
    backdrop.update(p, after, aspect);
  }

  function approach(t: number, aspect: number) {
    // Contact, residual lateral velocity, erosion ahead of the footpads and engine cutoff.
    // https://ntrs.nasa.gov/api/citations/19750023910/downloads/19750023910.pdf#page=9
    const remaining = Math.max(63 - t, 0);
    const u = remaining / 21;
    const landing = ease(t, 42, 63);
    const hold = ease(t, 63, 73);
    const launch = Math.max(t - 80, 0);
    const follow = ease(launch, 2.4, 6.8);
    // The 30 and 20 ft calls are altimeter readings. Interpolate the last few metres
    // to probe contact at 102:45:40, then lower the pads and fold the feelers in.
    // https://www.nasa.gov/wp-content/uploads/static/history/alsj/a11/a11.landing.html
    const settle = 1 - ease(t, 63, 64.22);
    const height = 1.474 * settle + 0.114 * remaining + 0.000020 * remaining ** 4;
    const drift = Math.max(64.22 - t, 0);
    eagle.position.set(-0.91 * drift * Math.exp(-0.012 * drift * drift), height, -15 * u * u);
    eagle.rotation.set(-0.036 * u, 0.23 * u, 0.021 * u, 'ZXY');
    descent.visible = true;
    const rise = 0.81 * launch * launch;
    ascent.position.set(0, rise, 0);
    contacts(height);
    lower((0.68 + 0.32 * u) * (1 - ease(t, 64.18, 64.9)), height + 0.3429);
    upper(ease(launch, 0, 0.19), Math.max(0, rise - 0.72));
    const spray = (0.15 + 0.76 * ease(t, 47, 63)) * (1 - ease(t, 64.4, 65.45));
    ejecta(t, eagle.position, spray);

    // The easterly sun was only about 11 degrees up at landing. Raise it for the
    // next day's departure. Keep shadows aligned to the moving landing site.
    const altitude = rad(t < 80 ? 10.8 : 21);
    scene.environmentIntensity = 0.81;
    sun.intensity = 5.2;
    rim.intensity = 0.26;
    fill.intensity = 0.26;
    sun.target.position.copy(eagle.position);
    sun.target.position.y += 2.1 + rise * follow;
    sun.position.set(-0.84, Math.tan(altitude), -0.54).multiplyScalar(51).add(sun.target.position);

    const azimuth = mix(0.99, 0.45, landing) - 0.82 * hold + 0.61 * follow;
    const elevation = mix(0.63, 0.01, landing) + 0.07 * hold - 0.21 * ease(launch, 0, 3.2) + 0.57 * follow;
    const wide = 18.8 + 2.6 * (1 - landing) - 2.7 * hold + 11 * ease(launch, 0, 3.25);
    const distance = mix(wide * Math.max(1, 1.03 / aspect), 12.5 * Math.max(1, 0.96 / aspect), follow);
    aim.copy(eagle.position);
    aim.y += mix(3.18 + rise * 0.54, 4.67 + rise, ease(launch, 2.55, 4.9));
    camera.position.set(Math.sin(azimuth) * Math.cos(elevation), Math.sin(elevation), Math.cos(azimuth) * Math.cos(elevation));
    camera.position.multiplyScalar(distance).add(aim);
    camera.lookAt(aim);
  }

  return {
    render(t: number) {
      const {clientWidth: w, clientHeight: h} = renderer.domElement;
      if (!w || !h) return;
      const top = Math.min(h * 0.1, 50);
      const bottom = Math.min(h * 0.32, h < 390 ? 100 : w < 480 ? 154 : 126);
      const frame = h - top - bottom;
      camera.setViewOffset(w, frame, 0, -top, w, h);
      surface.visible = t >= 42 && t < 88;
      backdrop.sky.visible = !surface.visible;
      if (surface.visible) approach(t, w / frame);
      else orbital(t, w / frame);

      // The solar-system renderer outlives this film. Leave its shadow state untouched.
      const shadows = renderer.shadowMap;
      const previous = {enabled: shadows.enabled, autoUpdate: shadows.autoUpdate, needsUpdate: shadows.needsUpdate};
      try {
        sun.castShadow = shadows.enabled = surface.visible;
        shadows.autoUpdate = false;
        shadows.needsUpdate = surface.visible;
        renderer.render(scene, camera);
      } finally {
        Object.assign(shadows, previous);
      }
    },
    dispose() {
      shade.dispose();
      disposeScene(scene);
      env.dispose();
    },
  };
}
