"use client";

import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";

// The three beam midpoints determine the mirror positions exactly. These two
// moving arrows illustrate propagation direction, not the light's speed.
export default function RingBeams({ scene, reduced }: { scene: THREE.Object3D; reduced: boolean }) {
  const arrows = useRef<THREE.Group>(null);
  const path = useMemo(() => {
    const midpoints = [1, 2, 3].map(i => scene.getObjectByName(`beam_${i}`));
    if (midpoints.some(m => !m)) return [];
    const mid = midpoints.map(m => {
      const mesh = m as THREE.Mesh;
      mesh.geometry.computeBoundingBox();
      return mesh.geometry.boundingBox!.getCenter(new THREE.Vector3()).applyMatrix4(mesh.matrix);
    });
    const sum = mid[0].clone().add(mid[1]).add(mid[2]);
    return mid.map(m => sum.clone().addScaledVector(m, -2));
  }, [scene]);
  const up = useMemo(() => new THREE.Vector3(0, 1, 0), []);
  const direction = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ clock }) => {
    if (!arrows.current || !path.length) return;
    arrows.current.children.forEach((arrow, i) => {
      const sign = i === 0 ? 1 : -1;
      const phase = (i * 1.5 + 0.32 + (reduced ? 0 : sign * clock.elapsedTime * 0.85)) % 3;
      const t = phase < 0 ? phase + 3 : phase;
      const j = Math.floor(t);
      const a = path[j], b = path[(j + 1) % 3];
      arrow.position.lerpVectors(a, b, t - j);
      arrow.quaternion.setFromUnitVectors(up, direction.subVectors(b, a).normalize().multiplyScalar(sign));
    });
  });
  return path.length ? (
    <group ref={arrows}>
      {["#56ebff", "#fff3ac"].map(color => (
        <mesh key={color} renderOrder={20}>
          <coneGeometry args={[0.00175, 0.0046, 12]} />
          <meshBasicMaterial color={color} transparent toneMapped={false} depthTest={false} depthWrite={false} />
        </mesh>
      ))}
    </group>
  ) : null;
}
