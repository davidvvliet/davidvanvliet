"use client";

import dynamic from "next/dynamic";
import Image from "next/image";
import Link from "next/link";
import { useRef, useState, type PointerEvent } from "react";
import type { Drag } from "./GoldenRecord";
import { SceneBoundary } from "./SceneBoundary";
import styles from "./SceneBoundary.module.css";

const GoldenRecord = dynamic(() => import("./GoldenRecord"), { ssr: false });
const CLICK_PX = 5;
const DRAG_RADIANS_PER_PX = 0.012;
const MAX_PITCH = 1.2; // Stop short of edge-on from above or below.

function RecordStill() {
  // The full-size plate is also the site icon. If the resized copy isn't
  // available, try the local original before falling back to a text link.
  const [source, setSource] = useState<"small" | "original" | "text">("small");
  if (source === "text") return <>Models</>;
  return (
    <Image src="/voyager1plate.png" alt="" draggable={false} width={1400} height={1403}
      sizes="(max-width: 767px) 24vw, 14vw" unoptimized={source === "original"}
      onError={() => setSource(source === "small" ? "original" : "text")} />
  );
}

export default function GoldenRecordLink({ fitWidth = false }: { fitWidth?: boolean }) {
  const drag = useRef<Drag>({ active: false, hover: false, yaw: 0, pitch: 0 });
  const last = useRef<{ id: number; x: number; y: number } | null>(null);
  const travel = useRef(0);
  const release = (e: PointerEvent) => {
    if (last.current?.id !== e.pointerId) return;
    drag.current.active = false;
    last.current = null;
  };
  const down = (e: PointerEvent) => {
    if (!e.isPrimary || e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    last.current = { id: e.pointerId, x: e.clientX, y: e.clientY };
    travel.current = 0;
    drag.current.active = true;
  };
  const move = (e: PointerEvent) => {
    if (last.current?.id !== e.pointerId) return;
    if (e.buttons === 0) return release(e);
    const d = drag.current;
    const dx = e.clientX - last.current.x, dy = e.clientY - last.current.y;
    travel.current += Math.hypot(dx, dy);
    d.yaw += dx * DRAG_RADIANS_PER_PX;
    d.pitch = Math.max(-MAX_PITCH, Math.min(MAX_PITCH, d.pitch + dy * DRAG_RADIANS_PER_PX));
    last.current = { id: e.pointerId, x: e.clientX, y: e.clientY };
  };
  return (
    <Link href="/models" prefetch={false} aria-label="Models" draggable={false} className={styles.recordLink}
      onPointerDown={down} onPointerMove={move} onPointerUp={release} onPointerCancel={release}
      onLostPointerCapture={release}
      onPointerEnter={() => (drag.current.hover = true)} onPointerLeave={() => (drag.current.hover = false)}
      onClick={(e) => {
        // The browser may send a click after a drag. Keyboard activation has detail 0.
        if (e.detail > 0 && travel.current >= CLICK_PX) e.preventDefault();
      }}>
      <SceneBoundary className={styles.record} fallback={<RecordStill />}>
        <GoldenRecord fitWidth={fitWidth} drag={drag} />
      </SceneBoundary>
    </Link>
  );
}
