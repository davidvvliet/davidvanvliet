"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Site, type TerrainMeta } from "./ground";
import { aetherLaunch, type AetherLaunch as Launch, type LaunchUi, type PartLabel } from "./launchScene";
import { chapters } from "./flight";
import { Orbit } from "./Orbit";
import styles from "./aether.module.css";

const SolarSystem = dynamic(() => import("../../components/SolarSystem").then((m) => m.SolarSystem), { ssr: false });

export type Star = { name: string; lightYears: number; spectral?: string; fact?: string } | null;
type Props = { embedded?: boolean; onStarHover?: (s: Star) => void; onDone?: () => void };

export default function AetherLaunch({ embedded = false, onStarHover, onDone }: Props) {
  const [attempt, setAttempt] = useState(0);
  const [launch, setLaunch] = useState<Launch | null>(null);
  const [status, setStatus] = useState<"loading" | "error" | "ready" | "playing" | "paused" | "complete">("loading");
  const [ui, setUi] = useState<LaunchUi>({ phase: "", caption: "", readout: "" });
  const [part, setPart] = useState<PartLabel>(null);
  const [star, setStar] = useState<Star>(null);
  useEffect(() => { onStarHover?.(part || ui.note ? null : star); }, [part, ui.note, star, onStarHover]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function terrain(file: string) {
      const response = await fetch(`/models/aether-launch/terrain.${file}`, { signal });
      if (!response.ok) throw new Error("Missing terrain");
      return response;
    }
    function failed() {
      if (signal.aborted) return;
      setLaunch(null);
      setStatus("error");
    }
    Promise.all([
      terrain("json").then((r) => r.json() as Promise<TerrainMeta>),
      terrain("bin").then((r) => r.arrayBuffer()),
    ]).then(([meta, bin]) => {
      if (signal.aborted) return;
      const scene = aetherLaunch(new Site(meta), bin, {
        ui: setUi, part: setPart, error: failed,
        ready() {
          if (embedded && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            scene.start();
            setStatus("playing");
          } else setStatus("ready");
        },
        done() { setStatus("complete"); onDone?.(); },
      });
      setLaunch(scene);
    }).catch(failed);
    return () => controller.abort();
  }, [attempt, embedded, onDone]);

  function play(from?: number) {
    launch?.start(from);
    setStatus("playing");
  }
  const playing = status === "playing", paused = status === "paused";
  return (
    <div className={embedded ? styles.inScene : styles.page}>
      {launch && <SolarSystem className={styles.canvas} extension={launch} scale="true" onStarHover={setStar} />}
      {!embedded && <div className={styles.title}>Altair Aether</div>}
      {part || ui.note ? (
        <div className={styles.star}>
          <span className={styles.starName}>{part ? part.name : ui.note}</span>
          {part && <span className={styles.starDim}>{part.size}</span>}
        </div>
      ) : !embedded && star && (
        <div className={styles.star}>
          <span className={styles.starName}>{star.name}</span>
          <span className={styles.starDim}>{star.lightYears > 0 ? star.lightYears.toLocaleString() + ' light-years' : 'Distance uncertain'}</span>
          {star.spectral && <span className={styles.starDim}>Type {star.spectral}</span>}
          {star.fact && <div className={styles.starFact}>{star.fact}</div>}
        </div>
      )}
      {ui.phase && (
        <>
          <div className={styles.phase}>
            <div className={styles.phaseName} aria-live="polite">{ui.phase}</div>
            <div className={styles.caption}>{ui.caption}</div>
          </div>
          <div className={styles.readout}>{ui.readout}</div>
        </>
      )}
      {ui.orbit && <Orbit o={ui.orbit} />}
      <div className={styles.controls}>
        {status === "error" ? (
          <button onClick={() => { setStatus("loading"); setAttempt(attempt + 1); }}>Load failed · Retry</button>
        ) : status === "loading" ? (
          <span role="status">Loading launch site…</span>
        ) : (
          <>
            <button className={styles.launch} onClick={() => {
              if (!playing && !paused) return play();
              launch?.pause(playing);
              setStatus(playing ? "paused" : "playing");
            }}>{playing ? "Pause" : paused ? "Resume" : status === "complete" ? "Replay" : "Launch"}</button>
            <select aria-label="Jump to chapter" value="" onChange={(e) => play(Number(e.target.value))}>
              <option value="" disabled>Chapters</option>
              {Object.entries(chapters).map(([name, from]) => <option key={name} value={from}>{name}</option>)}
            </select>
          </>
        )}
        <Link href="/models?probe=aether" prefetch={false}>Inspect ↗</Link>
      </div>
    </div>
  );
}
