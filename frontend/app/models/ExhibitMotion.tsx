import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";

export const bayView = (shot?: string) => shot === "Bomb bay" || shot === "Bay detail";

// The flight deck has one emissive atlas. Keep the existing environment
// capture and change exposure only while this detail view is mounted.
export function NightLighting({ scene }: { scene: THREE.Group }) {
  const { gl, invalidate } = useThree();
  useLayoutEffect(() => {
    const previous = gl.toneMappingExposure;
    const dials = new Map<THREE.MeshStandardMaterial, number>();
    gl.toneMappingExposure = 0.086;
    scene.traverse(node => {
      if (!(node instanceof THREE.Mesh)) return;
      for (const mat of [node.material].flat()) {
        if (!mat.emissiveMap || mat.name !== "b29_instruments" || dials.has(mat)) continue;
        dials.set(mat, mat.emissiveIntensity);
        const base = Math.max(0.01, mat.emissive.r, mat.emissive.g, mat.emissive.b);
        mat.emissiveIntensity = 2.4 / (gl.toneMappingExposure * base);
      }
    });
    invalidate();
    return () => {
      gl.toneMappingExposure = previous;
      for (const [mat, strength] of dials) mat.emissiveIntensity = strength;
      invalidate();
    };
  }, [scene, gl, invalidate]);
  return null;
}

// Only the display doors move. The exhibit stays fixed in the forward bay.
export function BayDoors({ scene, open, reduced }: { scene: THREE.Group; open: boolean; reduced: boolean }) {
  const invalidate = useThree(s => s.invalidate);
  const angle = useRef(0);
  const leaves = useMemo(() => [scene.getObjectByName("bay_port"), scene.getObjectByName("bay_starboard")], [scene]);
  useEffect(() => invalidate(), [invalidate, open]);
  useFrame((_, dt) => {
    const goal = open ? Math.PI / 2 : 0;
    if (goal === angle.current) return;
    const step = reduced ? Math.PI : Math.min(dt, 1 / 12) * 2.1;
    angle.current += THREE.MathUtils.clamp(goal - angle.current, -step, step);
    const a = THREE.MathUtils.smoothstep(angle.current, 0, Math.PI / 2) * Math.PI / 2;
    if (leaves[0]) leaves[0].rotation.x = a;
    if (leaves[1]) leaves[1].rotation.x = -a;
    if (angle.current !== goal) invalidate();
  });
  // A small inspection light below the airframe. The studio key is overhead.
  return open ? <pointLight position={[4.6, -0.2, -0.65]} color="#fff1dd" intensity={13} distance={5.8} /> : null;
}

// Start only on request. Slow enough to see the opposite rotation produced
// by crossing one of the chain drives. Leave both blades in place on pause.
export function Propellers({ scene, running }: { scene: THREE.Group; running: boolean }) {
  const invalidate = useThree(s => s.invalidate);
  const pair = useMemo(() => [scene.getObjectByName("propeller_left"), scene.getObjectByName("propeller_right")], [scene]);
  useEffect(() => { if (running) invalidate(); }, [invalidate, running]);
  useFrame((_, dt) => {
    if (!running || !pair[0] || !pair[1]) return;
    const a = (pair[0].rotation.z + Math.min(dt, 1 / 12) * 2.8) % (2 * Math.PI);
    pair[0].rotation.z = a;
    pair[1].rotation.z = -a;
    invalidate();
  });
  return null;
}
