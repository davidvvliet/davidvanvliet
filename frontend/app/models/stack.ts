import * as THREE from "three";
import { batch } from "./batches";

// SpaceX V3 vehicle summary, p. 20. Both models use +X for the windward
// side. The ship's skirt sits at Y=0 and the booster's bells at Y=0.
// https://www.nationalacademies.org/cdn/materials/a1f3af75-9ea8-40f0-a966-3ae70c7112e0#page=20
export const interfaceHeight = 72.3;
export const inspectionGap = 7.2; // display spacing only
export const isStage = (name: string) => name === "starship" || name === "superheavy";

type Range = { end: number; engine?: string };
const picks = new WeakMap<THREE.Object3D, Range[]>();

export function installedPart(node: THREE.Object3D | null, face?: number | null): string | undefined {
  if (node && face != null) {
    const list = picks.get(node);
    if (list) return list.find(entry => face < entry.end)?.engine;
  }
  // GLTFLoader can name the submeshes of every multi-material nozzle
  // after the first engine. The outer node identifies the actual station.
  let station: string | undefined;
  for (let o = node; o; o = o.parent) {
    const match = /^(ship_engine_(?:sl|vac)_\d+|booster_engine_\d+)_/.exec(o.name);
    if (match) station = match[1];
  }
  return station;
}

// Keep a triangle-to-engine lookup even after batching the bells by finish.
export function packStage(source: THREE.Group) {
  source.updateMatrixWorld(true);
  const meshes: THREE.Mesh[] = [];
  source.traverseVisible(o => { if (o instanceof THREE.Mesh) meshes.push(o); });
  const stage = new THREE.Group();
  batch(stage, meshes, (mesh, ranges) => {
    picks.set(mesh, ranges.map(({ end, part }) => ({ end, engine: installedPart(part) })));
  });
  return stage;
}
