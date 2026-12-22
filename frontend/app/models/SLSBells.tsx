"use client";

import { Component, Suspense, useLayoutEffect, useMemo } from "react";
import { useGLTF } from "@react-three/drei";
import { useThree } from "@react-three/fiber";
import * as THREE from "three";
import { groupOf } from "./parts";

// A failed optional close-up should leave the flight geometry in place.
export default class SLSBells extends Component<{ source: THREE.Group; stage: THREE.Group }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }

  render() {
    return this.state.failed ? null : <Suspense fallback={null}><Bells {...this.props} /></Suspense>;
  }
}

function Bells({ source, stage }: { source: THREE.Group; stage: THREE.Group }) {
  const { scene } = useGLTF("/models/rs25.glb", "/draco/");
  const invalidate = useThree(s => s.invalidate);
  // The powerheads sit above the heat shield. Draw only the exposed
  // nozzle assembly, with four transforms per finish and no geometry copies.
  const parts = useMemo(() => {
    const mounts = source.children.filter(n => /^rs25_[0-3]$/.test(n.name));
    if (mounts.length !== 4) return [];
    const frames = mounts.map(m => {
      const box = new THREE.Box3().setFromObject(m, true);
      const exit = box.getCenter(new THREE.Vector3()).setY(box.min.y);
      return new THREE.Matrix4().makeRotationFromQuaternion(m.quaternion).setPosition(exit);
    });
    scene.updateMatrixWorld(true);
    const detail: THREE.InstancedMesh[] = [];
    scene.traverse(o => {
      if (!(o instanceof THREE.Mesh) || groupOf(o, scene) !== "nozzle") return;
      const mesh = new THREE.InstancedMesh(o.geometry, o.material, frames.length);
      frames.forEach((frame, i) => mesh.setMatrixAt(i, frame.clone().multiply(o.matrixWorld)));
      detail.push(mesh);
    });
    return detail;
  }, [scene, source]);

  useLayoutEffect(() => {
    const flight: THREE.Material[] = [];
    if (parts.length) stage.traverse(o => {
      if (o instanceof THREE.Mesh && o.material.name === "sls_rs25") {
        flight.push(o.material);
        o.material.visible = false;
      }
    });
    invalidate();
    return () => {
      for (const mat of flight) mat.visible = true;
      for (const mesh of parts) mesh.dispose();
      invalidate();
    };
  }, [parts, stage, invalidate]);
  return <>{parts.map(o => <primitive key={o.uuid} object={o} />)}</>;
}
