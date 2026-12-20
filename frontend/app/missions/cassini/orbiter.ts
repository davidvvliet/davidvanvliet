import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { reflectionRig } from '../../models/reflectionRig';
import { batchRigidParts } from './batch';
import { createDescent } from './descent';

// The orbit shots are an illustration in the spacecraft's local frame (metres).
// The distant planet is a backdrop. Only the cruise uses heliocentric coordinates.
const ease = THREE.MathUtils.smoothstep;
const lerp = THREE.MathUtils.lerp;
const origin = new THREE.Vector3(1.476, -1.161049, 0);
const assemblies = new Set(['front_shield', 'back_cover', 'descent_module']);

export function splitProbe(craft: THREE.Group) {
  // Invert the installation transform in cassini.glb. The 139 installed parts
  // and the standalone model share geometry, so there is no second download.
  const probe = new THREE.Group();
  probe.position.copy(origin);
  probe.rotation.z = Math.PI / 2;
  craft.add(probe);
  for (const node of [...craft.children]) {
    if (assemblies.has(node.userData.assembly)) probe.attach(node);
  }
  const lander = probe.clone();
  lander.position.setScalar(0);
  lander.quaternion.identity();
  return {probe, lander};
}

function disposeObject(root: THREE.Object3D) {
  const resources = new Set<THREE.BufferGeometry | THREE.Material | THREE.Texture>();
  root.traverse(obj => {
    if (!(obj instanceof THREE.Mesh || obj instanceof THREE.Points)) return;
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

// Cast a shadow across the rings analytically, so a close pass needs no shadow map.
function saturn() {
  const planet = new THREE.Group();
  const loader = new THREE.TextureLoader();
  const map = (url: string) => {
    const texture = loader.load(url);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
  };
  const globe = new THREE.Mesh(new THREE.SphereGeometry(1, 96, 56), new THREE.MeshLambertMaterial({
    map: map('/saturn.jpg'), color: 0xffedcf, emissive: 0x030305, fog: false,
  }));
  globe.scale.y = 0.91;
  const ring = new THREE.RingGeometry(1.24, 2.27, 176);
  ring.rotateX(-Math.PI / 2);
  const pos = ring.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    ring.attributes.uv.setXY(i, (Math.hypot(pos.getX(i), pos.getZ(i)) - 1.24) / 1.03, 0.5);
  }
  const rings = new THREE.Mesh(ring, new THREE.MeshBasicMaterial({
    map: map('/saturn-ring.png'), color: 0xfbe1ba, side: THREE.DoubleSide, transparent: true,
    depthWrite: false, opacity: 0.88, vertexColors: true, fog: false,
  }));
  const colors = new THREE.BufferAttribute(new Float32Array(pos.count * 3), 3);
  const light = new THREE.Vector3(-0.86, 0.2, 0.46).normalize();
  for (let i = 0; i < pos.count; i++) {
    const v = new THREE.Vector3().fromBufferAttribute(pos, i);
    const shade = v.dot(light) > 0 ? 1 : lerp(0.08, 1, ease(v.cross(light).length(), 0.94, 1.02));
    colors.setXYZ(i, shade, shade, shade);
  }
  ring.setAttribute('color', colors);
  planet.add(globe, rings);
  return planet;
}

function stars() {
  const positions = new Float32Array(1300 * 3);
  let seed = 37;
  for (let i = 0; i < positions.length; i++) {
    seed = (seed * 16807) % 2147483647;
    positions[i] = (seed / 2147483647 - 0.5) * (i % 3 === 2 ? 180 : 990);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  const points = new THREE.Points(geo, new THREE.PointsMaterial({
    color: 0xbad6fe, size: 1, sizeAttenuation: false, transparent: true, opacity: 0.6,
  }));
  points.position.z = -850;
  return points;
}

export async function loadOrbiter(renderer: THREE.WebGLRenderer, signal: AbortSignal) {
  const response = await fetch('/models/cassini.glb', {signal});
  if (!response.ok) throw new Error('Cassini unavailable');
  const { scene: craft } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
    .parseAsync(await response.arrayBuffer(), '/models/');
  if (signal.aborted) {
    disposeObject(craft);
    throw new DOMException('Flight ended', 'AbortError');
  }
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.05, 1300);
  const env = reflectionRig(renderer);
  scene.environment = env.texture;
  scene.environmentIntensity = 0.87;
  scene.background = new THREE.Color(0x03050a);
  const { probe, lander } = splitProbe(craft);
  const descent = createDescent(lander);
  for (const group of [craft, probe, lander]) batchRigidParts(group);
  const planet = saturn();
  const field = stars();
  const sun = new THREE.DirectionalLight(0xffedd2, 2.65);
  sun.position.set(-8, 5, 3);
  const edge = new THREE.DirectionalLight(0xb0cffa, 3.7);
  edge.position.set(4, 1, -5);
  // At the end of the flight, haze progressively obscures the bus.
  const haze = new THREE.FogExp2(0xf2c387, 0);
  const fire = new THREE.Color(0xff762e);
  scene.fog = haze;
  scene.add(planet, field, sun, edge, craft, new THREE.HemisphereLight(0xbddfff, 0x684426, 0.32));

  function render(t: number) {
    // Compose within the unobstructed area. A phone can lose almost a third
    // of the canvas to the controls. Extend the view behind them as overscan.
    const {clientWidth: w, clientHeight: h} = renderer.domElement;
    if (!w || !h) return;
    const reserved = Math.min(0.30 * h, h < 390 ? 100 : w < 480 ? 132 : 106);
    const top = Math.min(0.07 * h, 26);
    const frameHeight = h - reserved + top;
    const aspect = w / frameHeight;
    if (t >= 36 && t < 49) {
      descent.update((t - 36) / 13, aspect);
      descent.camera.setViewOffset(w, frameHeight, 0, -top, w, h);
      renderer.render(descent.scene, descent.camera);
      return;
    }
    // Hold a single coherent camera move across Saturn arrival and release.
    const after = t >= 59;
    const arrival = ease(t, 19, 27);
    const release = Math.max(0, t - 27);
    const pull = ease(t, 27, 36);
    const tour = ease(t, 59, 67);
    const plunge = ease(t, 67, 78.5);
    const width = Math.min(1.45, aspect);
    const fit = Math.max(1, 0.94 / aspect);
    camera.setViewOffset(w, frameHeight, 0, -top, w, h);
    camera.position.z = (after ? 18 - 5 * tour + 12 * plunge : 23 - 12 * arrival + 1.4 * pull) * fit;

    // ESA's planned spring release, 0.35 m/s with a spin of 7.5 rpm.
    // https://www.esa.int/Science_Exploration/Space_Science/Cassini-Huygens/Huygens_sets_off_with_correct_spin_and_speed
    probe.visible = !after;
    probe.position.x = origin.x + 0.35 * release;
    probe.rotation.x = release * Math.PI / 4;
    const bank = after ? 0.32 - 0.6 * tour + 0.2 * plunge : -0.19 + 0.35 * arrival - 0.1 * pull;
    const yaw = after ? 1.05 - 1.72 * tour - 0.92 * plunge : -0.43 - 0.38 * arrival + 0.48 * pull;
    craft.rotation.set(after ? 0.38 + 0.21 * tour : 0.35 - 0.21 * arrival, yaw, bank, 'ZXY');
    craft.position.set(after ? 1.35 * width * (1 - tour) : -1.15 * width - 1.3 * pull, after ? 0 : 0.8 * arrival, 0);
    const radius = after ? 131 - 38 * tour + 280 * plunge : 82 - 26 * arrival;
    planet.scale.setScalar(radius);
    planet.rotation.set(after ? -0.1 - 0.27 * tour : 0.26, 0, after ? -0.36 + 0.68 * tour : 0.31, 'ZXY');
    planet.position.set(after ? -75 * width * (1 - tour) : (52 + 43 * arrival) * width,
      after ? -55 - 26 * tour - 190 * plunge : 25 + 14 * arrival, -330 - 84 * plunge);
    field.rotation.z = -0.08 * t / 80;
    // The planet is a distant backdrop. Exclude it from the local fog.
    const entry = ease(t, 74, 78.7);
    haze.density = 0.047 * entry;
    craft.position.y -= 1.8 * entry;
    sun.color.set(0xffedd2).lerp(fire, entry);
    sun.intensity = 2.65 + 4 * entry;
    renderer.render(scene, camera);
  }
  return {
    render,
    dispose() {
      descent.dispose();
      disposeObject(lander);
      disposeObject(scene);
      env.dispose();
    },
  };
}
