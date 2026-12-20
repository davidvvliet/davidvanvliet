"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Lightformer, useGLTF } from "@react-three/drei";
import * as THREE from "three";

// The golden record cover from our Voyager model (public/golden-record.glb: 30.7 cm across,
// 1.3 cm thick, engravings as colour + normal maps), turning about its vertical axis like a spun coin.
const URL = "/golden-record.glb";
// The spin is slowest while the engraved face (toward the camera at angle 0) is in
// view and speeds up while the plain back is turned: speed = front speed ×
// (1 + (BACK_SPEEDUP − 1) × (1 − cos θ) / 2), a smooth slow-fast-slow. With these,
// a turn takes about 4.7 s and the face is in view about 78% of it.
const FRONT_TURN_SECONDS = 40 / 3; // a turn's length if it kept the front speed all the way round
const BACK_SPEEDUP = 8; // how much faster it turns with its back to the camera
const RETURN_RATE = 4; // per second: how fast a released disc settles back
// Radians the lights are turned toward the camera, so the upright disc's face mirrors the bright
// panel that sits overhead in the dashboard (where the view is from above) instead of the dark horizon.
const LIGHT_TILT = 0.7;

// Pointer drag, in radians: yaw (sideways) and pitch (tilt). Read every frame, so it lives in a ref.
export type Drag = { active: boolean; hover: boolean; yaw: number; pitch: number };

function Record({ spin, drag }: { spin: boolean; drag: React.RefObject<Drag> }) {
  const { scene } = useGLTF(URL);
  const held = useRef<THREE.Group>(null);
  const turn = useRef<THREE.Group>(null);
  // Centre the disc at the origin whatever the export's origin is.
  const centred = useMemo(() => {
    const copy = scene.clone();
    const c = new THREE.Box3().setFromObject(copy).getCenter(new THREE.Vector3());
    copy.position.sub(c);
    return copy;
  }, [scene]);
  useFrame((_, dt) => {
    const d = drag.current;
    if (!held.current || !turn.current) return;
    // The spin pauses while hovered or held; on release the drag eases back to zero and the spin carries on.
    if (spin && !d.active && !d.hover) {
      const r = turn.current.rotation;
      const speedup = 1 + ((BACK_SPEEDUP - 1) * (1 - Math.cos(r.y))) / 2;
      r.y = (r.y + (dt * 2 * Math.PI * speedup) / FRONT_TURN_SECONDS) % (2 * Math.PI);
    }
    if (!d.active) {
      const k = Math.exp(-dt * RETURN_RATE);
      d.yaw *= k;
      d.pitch *= k;
    }
    held.current.rotation.set(d.pitch, d.yaw, 0);
  });
  return (
    <group ref={held}>
      <group ref={turn} rotation={[0, spin ? 0 : -0.5, 0]}>
        <primitive object={centred} />
      </group>
    </group>
  );
}

const CAMERA_Z = 0.66;

// In a cell narrower than it is tall (the phone layout), back the camera off so
// the disc fits the width instead of the height and its face isn't cut off.
function FitWidth() {
  const { camera, size } = useThree();
  useEffect(() => {
    camera.position.z = CAMERA_Z / Math.min(1, size.width / size.height);
  }, [camera, size.width, size.height]);
  return null;
}

export default function GoldenRecord({ fitWidth, drag }: { fitWidth: boolean; drag: React.RefObject<Drag> }) {
  const [spin, setSpin] = useState(true);
  useEffect(() => {
    const q = window.matchMedia("(prefers-reduced-motion: reduce)");
    const set = () => setSpin(!q.matches);
    set();
    q.addEventListener("change", set);
    return () => q.removeEventListener("change", set);
  }, []);
  return (
    <Canvas camera={{ fov: 30, position: [0, 0, CAMERA_Z], near: 0.05, far: 5 }} dpr={[1, 2]}
      gl={{ alpha: true, antialias: true }} aria-label="Voyager golden record cover">
      {/* The models dashboard's lighting (app/models/ModelsDashboard.tsx), which shows the gold best. */}
      <ambientLight intensity={0.25} />
      <directionalLight position={[5, 7, 6]} intensity={3} />
      <directionalLight position={[-6, -1, -3]} intensity={0.6} />
      <Environment resolution={64} environmentRotation={[LIGHT_TILT, 0, 0]}>
        <Lightformer form="rect" intensity={2} position={[0, 5, 0]} scale={[10, 10, 1]} rotation-x={Math.PI / 2} />
        <Lightformer form="rect" intensity={0.8} position={[-5, 1, 3]} scale={[6, 4, 1]} rotation-y={Math.PI / 3} />
        <Lightformer form="rect" intensity={0.4} position={[5, -1, -3]} scale={[6, 4, 1]} rotation-y={-Math.PI / 1.5} />
      </Environment>
      {fitWidth && <FitWidth />}
      <Suspense fallback={null}>
        <Record spin={spin} drag={drag} />
      </Suspense>
    </Canvas>
  );
}

useGLTF.preload(URL);
