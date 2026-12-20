"use client";

import { usePageStore } from "../../store/pageStore";
import { run } from "../../terminal/run";
import AetherLaunch, { type Star } from "./AetherLaunch";

const inOrbit = () => usePageStore.getState().pushTerminalLines([
  `__GRAY__Aether is in orbit. Use "${run("launch off", "launch off")}" to go back.`,
]);

// The terminal shares the launch page's flight and controls inside the home panel.
export default function AetherScene({ onStarHover }: { onStarHover?: (s: Star) => void }) {
  return <AetherLaunch embedded onStarHover={onStarHover} onDone={inOrbit} />;
}
