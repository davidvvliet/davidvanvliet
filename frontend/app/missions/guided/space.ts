import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { reflectionRig } from '../../models/reflectionRig';
import { batchRigidParts } from '../cassini/batch';

// Resources shared by the shots of one flight outlive the individual vehicles.
// The player owns this cache and disposes it after the last scene.
export function skyMaps() {
  let lighting: ReturnType<typeof reflectionRig> | undefined;
  const images = new Map<string, Promise<THREE.Texture>>();
  const controller = new AbortController();
  const { signal } = controller;
  async function read(url: string) {
    const r = await fetch(url, { signal });
    if (!r.ok) throw new Error('Missing map ' + url);
    const bitmap = await createImageBitmap(await r.blob(), { imageOrientation: 'flipY', colorSpaceConversion: 'none' });
    if (signal.aborted) { bitmap.close(); signal.throwIfAborted(); }
    const map = new THREE.Texture(bitmap);
    map.userData.shared = true;
    map.colorSpace = THREE.SRGBColorSpace;
    map.needsUpdate = true;
    return map;
  }
  return {
    // One reflection probe per player, even when two shots share a vehicle.
    environment(renderer: THREE.WebGLRenderer) {
      signal.throwIfAborted();
      lighting ??= reflectionRig(renderer);
      return lighting.texture;
    },
    get(url: string) {
      let image = images.get(url);
      if (!image) {
        image = read(url).catch(e => { images.delete(url); throw e; });
        images.set(url, image);
      }
      return image;
    },
    dispose() {
      controller.abort();
      lighting?.dispose();
      for (const p of images.values()) void p.then(map => { map.image.close(); map.dispose(); }, () => {});
      images.clear();
    },
  };
}
export type Maps = ReturnType<typeof skyMaps>;

export function release(root: THREE.Object3D) {
  const resources = new Set<THREE.BufferGeometry | THREE.Material | THREE.Texture>();
  root.traverse(o => {
    if (o instanceof THREE.InstancedMesh) o.dispose();
    if (!(o instanceof THREE.Mesh || o instanceof THREE.Line || o instanceof THREE.Points || o instanceof THREE.Sprite)) return;
    resources.add(o.geometry);
    for (const m of [o.material].flat()) {
      resources.add(m);
      for (const p of Object.values(m)) if (p instanceof THREE.Texture && !p.userData.shared) resources.add(p);
    }
  });
  for (const r of resources) {
    if (r instanceof THREE.Texture) r.image?.close?.();
    r.dispose();
  }
}

export async function spacecraft(id: string, signal: AbortSignal) {
  const response = await fetch('/models/' + id + '.glb', {signal});
  if (!response.ok) throw new Error(id + ' unavailable');
  const { scene } = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
    .parseAsync(await response.arrayBuffer(), '/models/');
  if (signal.aborted) { release(scene); signal.throwIfAborted(); }
  return scene;
}

// Preserve glTF world transforms when folding nested multi-material primitives
// into a rigid stage. Bake geometry once, keeping the original material maps.
export function batch(group: THREE.Object3D) {
  const parts: THREE.Mesh[] = [];
  group.traverse(o => { if (o instanceof THREE.Mesh) parts.push(o); });
  for (const part of parts) {
    if (part.parent !== group) group.attach(part);
    if (!part.geometry.attributes.uv) {
      const count = part.geometry.attributes.position.count;
      part.geometry.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(count * 2), 2));
    }
  }
  batchRigidParts(group);
}

// The entire window still gets pixels behind the terminal. Optical centre and
// scale are set by the unobstructed portion above the scrubber.
export function frame(renderer: THREE.WebGLRenderer, camera: THREE.PerspectiveCamera) {
  const w = Math.max(1, renderer.domElement.clientWidth);
  const h = Math.max(1, renderer.domElement.clientHeight);
  const bottom = Math.min(h * 0.32, h < 390 ? 103 : w < 480 ? 150 : 122);
  const top = Math.min(h * 0.07, 26);
  const height = h - bottom + top;
  camera.setViewOffset(w, height, 0, -top, w, h);
  return w / height;
}

export function stars() {
  const geo = new THREE.BufferGeometry();
  const points = [], colors = [];
  let seed = 739;
  const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let i = 0; i < 2200; i++) {
    const k = 0.018 + 0.62 * rnd() ** 8;
    points.push((rnd() - 0.5) * 3200, (rnd() - 0.5) * 1900, -1800);
    colors.push(k * (0.6 + rnd() * 0.58), k, k * 1.15);
  }
  geo.setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  return new THREE.Points(geo, new THREE.PointsMaterial({
    sizeAttenuation: false, size: 1, vertexColors: true, transparent: true, opacity: 0.72,
  }));
}
