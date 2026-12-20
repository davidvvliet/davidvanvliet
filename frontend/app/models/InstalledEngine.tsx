"use client";

import { useLayoutEffect, useMemo } from "react";
import { useGLTF } from "@react-three/drei";
import * as THREE from "three";
import { presentation } from "./presentation";

export type Engine = {
  name: string;
  probe: "raptor3" | "raptor3vac";
  exit: THREE.Vector3;
  rotation: THREE.Quaternion;
};

export function installedPart(node: THREE.Object3D | null): string | undefined {
  for (let o = node; o; o = o.parent) {
    const match = /^(ship_engine_(?:sl|vac)_\d+|booster_engine_\d+)_/.exec(o.name);
    if (match) return match[1];
  }
}

// Compression can recenter and scale individual meshes. Measure the exit in
// the assembled scene rather than assuming that the node origin survived.
export function engineAt(scene: THREE.Object3D, name: string): Engine | null {
  const nozzle = scene.getObjectByName(name + "_nozzle");
  if (!nozzle) return null;
  const box = new THREE.Box3().setFromObject(nozzle, true);
  const exit = box.getCenter(new THREE.Vector3());
  exit.y = box.min.y;
  return {
    name, exit, rotation: nozzle.getWorldQuaternion(new THREE.Quaternion()),
    probe: name.includes("_vac_") ? "raptor3vac" : "raptor3",
  };
}

export function engineFrame(engine: Engine) {
  const view = presentation(engine.probe);
  const vacuum = engine.probe === "raptor3vac";
  const target = engine.exit.clone();
  target.y += vacuum ? 2.37 : 1.47;
  return {
    direction: new THREE.Vector3().fromArray(view.direction).applyQuaternion(engine.rotation).toArray(),
    target: target.toArray(), radius: vacuum ? 2.6 : 1.55,
  };
}

// Load one full-detail engine only on inspection. The entire stage is still
// present in memory. It is hidden only when the replacement is ready.
export function InstalledEngine({ engine, stage }: { engine: Engine; stage: THREE.Object3D }) {
  const gltf = useGLTF(`/models/${engine.probe}.glb`, "/draco/");
  const copy = useMemo(() => gltf.scene.clone(true), [gltf.scene]);
  useLayoutEffect(() => {
    stage.visible = false;
    return () => { stage.visible = true; };
  }, [stage]);
  return <group position={engine.exit} quaternion={engine.rotation}><primitive object={copy} /></group>;
}
