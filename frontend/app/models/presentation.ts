import * as THREE from "three";
import shots from "./views.json";

// In glTF's y-up metres. A radius frames one detail independently of long booms.
// Without it we fit the whole model, scaled by the optional framing adjustment.
// The card and Blender's thumbnail.py read the same opening view.
export type Viewpoint = { direction: number[]; target?: number[]; radius?: number; scale?: number };
// A camera inside a vehicle cannot back up through its wall on a narrow screen.
// Keep its distance fixed and widen the lens for portrait displays instead.
type Detail = Viewpoint & { label: string; station?: { distance: number; fov: number } };
type Presentation = Viewpoint & {
  cutaway?: string; rim?: boolean; views?: Detail[];
  interior?: Viewpoint; sections?: Detail[];
  separated?: Viewpoint; released?: Viewpoint;
};
const views: Record<string, Presentation> = shots;
const fallback: Presentation = { direction: [0.6, 0.45, 0.66] };
export const presentation = (probe: string) => views[probe] ?? fallback;

export function compose(view: Viewpoint, sphere: THREE.Sphere, fov: number, aspect: number) {
  const half = THREE.MathUtils.degToRad(fov) / 2;
  const narrow = Math.atan(Math.tan(half) * Math.min(1, aspect));
  const radius = (view.radius ?? sphere.radius) * (view.scale ?? 1);
  return {
    dir: new THREE.Vector3().fromArray(view.direction).normalize(),
    target: view.target ? new THREE.Vector3().fromArray(view.target) : sphere.center.clone(),
    dist: radius * 1.15 / Math.sin(narrow),
  };
}
