"use client";

import studio from "./steel.json";
import { memo } from "react";
import { Environment, Lightformer } from "@react-three/drei";

// Lights and local studio reflections for the model viewers (no HDR download), so foil and
// metal read as metal. The ring of soft panels around the horizon gives tall, vertical metal
// (Starship's steel) something to reflect; with only the overhead panel it went black.
const RING = [0, 1, 2, 3].map((k) => {
  const a = (k * Math.PI) / 2 + Math.PI / 4;
  return [Math.cos(a) * 8, 0, Math.sin(a) * 8] as [number, number, number];
});

function StudioLights({ rim = false, steel = false }: { rim?: boolean; steel?: boolean }) {
  // A single local environment capture for the two stainless vehicles.
  // Alternate narrow strips with broad skylight. A low, warm card keeps
  // the underside of the engine bells readable even straight up the axis.
  if (steel) return <>
    <hemisphereLight args={["#dceaff", "#bfaca3", 0.52]} />
    {studio.lights.map(({position, color, intensity}, i) =>
      <directionalLight key={i} position={position as [number, number, number]} color={color} intensity={intensity} />)}
    <Environment resolution={128}>
      <color attach="background" args={[studio.background]} />
      {studio.cards.map(({position, size, color, intensity}, i) =>
        <Lightformer key={i} position={position as [number, number, number]} scale={[size[0], size[1], 1]} color={color} intensity={intensity} />)}
    </Environment>
  </>;
  return (
    <>
      <ambientLight intensity={rim ? 0.18 : 0.25} />
      <directionalLight position={rim ? [4, 6, 1] : [5, 7, 6]} color={rim ? "#ffedd4" : "white"} intensity={rim ? 2.1 : 3} />
      <directionalLight position={rim ? [-3, 2, -5] : [-6, -1, -3]} color={rim ? "#acd6ff" : "white"} intensity={rim ? 4.4 : 0.6} />
      <Environment resolution={rim ? 128 : 64}>
        {rim && <>
          <Lightformer form="rect" color="#b7d8ff" intensity={4} position={[-4, 2, 3]} scale={[1.6, 10, 1]} rotation-y={1} />
          <Lightformer form="rect" color="#ffebd1" intensity={3} position={[3, 0, -3]} scale={[1.5, 11, 1]} rotation-y={-1} />
        </>}
        <Lightformer form="rect" intensity={2} position={[0, 5, 0]} scale={[10, 10, 1]} rotation-x={Math.PI / 2} />
        <Lightformer form="rect" intensity={0.8} position={[-5, 1, 3]} scale={[6, 4, 1]} rotation-y={Math.PI / 3} />
        <Lightformer form="rect" intensity={0.4} position={[5, -1, -3]} scale={[6, 4, 1]} rotation-y={-Math.PI / 1.5} />
        {RING.map((p, i) => (
          <Lightformer key={i} form="rect" intensity={rim ? 0.45 : 0.6} position={p} scale={[4, 12, 1]} />
        ))}
      </Environment>
    </>
  );
}

// A camera preset or pointer event must not recapture the environment.
export default memo(StudioLights);
