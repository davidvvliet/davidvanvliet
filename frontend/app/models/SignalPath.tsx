import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { stepTime, type Signal } from "./voyager";

export default function SignalPath({ scene, signal, reduced, hidden, boxes, offsets }: {
  scene: THREE.Group; signal: Signal; reduced: boolean; hidden: boolean;
  boxes: Map<string, THREE.Box3>; offsets?: Map<string, THREE.Vector3>;
}) {
  const { from, to, start, elapsed } = signal;
  const invalidate = useThree(s => s.invalidate);
  const dot = useRef<THREE.Mesh>(null);
  const path = useRef<THREE.Group>(null);
  const arc = useMemo(() => {
    function terminal(name: string) {
      const box = boxes.get(name);
      if (!box) return new THREE.Vector3(0, offsets ? 1.05 : .62, 0);
      const point = box.getCenter(new THREE.Vector3()).setY(box.max.y + .025);
      const delta = offsets?.get(name);
      return delta ? point.add(delta) : point;
    }
    const a = terminal(from), b = terminal(to);
    const top = offsets ? 1.12 : .68;
    return new THREE.CubicBezierCurve3(a, a.clone().setY(top), b.clone().setY(top), b);
  }, [boxes, offsets, from, to]);
  const recorder = useMemo(() => scene.getObjectByName("recorder"), [scene]);
  const reels = useMemo(() => ["tape_supply", "tape_takeup"].map(id => scene.getObjectByName(id)), [scene]);
  useEffect(() => { invalidate(); }, [invalidate, signal]);
  useFrame(() => {
    if (!dot.current || !path.current) return;
    // Wait for both terminals to arrive as the equipment bays spread apart.
    path.current.visible = !hidden && Math.abs((recorder?.position.y ?? 0) - (offsets ? .22 : 0)) < .003;
    const t = Math.min(1, (elapsed + (start === null ? 0 : performance.now() - start)) / stepTime);
    arc.getPointAt(reduced || (start === null && !elapsed) ? 1 : t, dot.current.position);
    if (to === "recorder" && !reduced) {
      // Both hubs wind together at different speeds as their pack radii differ.
      if (reels[0]) reels[0].rotation.y = -t * Math.PI * 2.6;
      if (reels[1]) reels[1].rotation.y = -t * Math.PI * 2;
    }
    if (!reduced && start !== null && t < 1) invalidate();
  });
  return <group ref={path}>
    <mesh>
      <tubeGeometry args={[arc, 36, .0065, 6, false]} />
      <meshBasicMaterial side={THREE.BackSide} color="#062318" toneMapped={false} />
    </mesh>
    <mesh>
      <tubeGeometry args={[arc, 36, .0042, 6, false]} />
      <meshBasicMaterial color="#22e568" toneMapped={false} />
    </mesh>
    <mesh ref={dot}>
      <boxGeometry args={[.029, .029, .029]} />
      <meshBasicMaterial color="#daffdd" toneMapped={false} />
    </mesh>
  </group>;
}
