"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { PerspectiveCamera, View, useGLTF } from "@react-three/drei";
import { compose, presentation } from "./presentation";
import { isStage } from "./stack";
import StudioLights from "./StudioLights";
import * as THREE from "three";
import ModelsDashboard, { Viewer, type Focusable } from "./ModelsDashboard";
import styles from "./models.module.css";
import Header from "./Header";
import { PHOTOS } from "./photos";
import { FinRocketReadout, FinRocketView, ServoMarker, type FinRocketData, type Held } from "../circuits/finrocket/FinRocket";

export type Published = {
  probe: string; listed: boolean; title: string; page: string | null; thumb: boolean; logos: string[]; explore: boolean; focus: Focusable[]; explode: string[]; insideFlip: string | null; light: string[]; play: { part?: string; button?: string; note?: string; light?: [number, number] } | null; internal: boolean; grid: boolean;
  pivot: [number, number, number] | null; // the point the card turns about: the spec's viewer.pivot part's centre
  sources: { title: string; url: string; licence: string | null; cited: number }[];
};

// A circuit board's parts, grouped into blocks (scripts/circuit/build.py).
export type Board = {
  board: string; title: string; purpose: string;
  source: { title: string; url: string; author: string; licence: string };
  blocks: { name: string; parts: { ref: string; value: string; package: string }[] }[];
  drives?: string; // the model the board steers (its recipe's "drives"), shown beside it
  finrocket?: FinRocketData; // that model's numbers, added by the /circuits page for "finrocket"
};

// The card camera; scripts/blender/thumbnail.py renders the thumbnail from the same view.
const FOV = 35;
const TURN_SECONDS = 20;

// The logos in each card's top right corner (and the detailed view's), from the spec's "logos": who
// built the real vehicle first (the grid lists models in ORGS order, then anyone else, then LAST), then who else
// built it, each centred under the first. NASA's and SpaceX's are from Wikimedia Commons (public domain);
// JPL's red letters too (public domain, trademarked). North American Aviation's (copyright Boeing) and
// Rocketdyne's 1959 logo are English Wikipedia's fair-use files, recoloured light for the dark cards.
// Thiokol's 1950-1990 script logo is Wikimedia Commons' ThiokolLogo.PNG (public domain text logo,
// trademarked), recoloured the same way. ESA's is Wikimedia Commons' ESA_logo.svg (public domain:
// "simple geometric shapes or text", trademarked), filled light. Honeywell's is Wikimedia Commons'
// Honeywell_logo.svg (public domain, trademarked), as it is. InvenSense's is Wikimedia Commons' InvenSense_logo.jpg
// (public domain, trademarked), its white made clear, the navy light and the red brighter. Polaroid's 1960-1991 logo
// (the Land Camera 1000's) is Wikimedia Commons' Polaroid-1960.svg by Thewritestuff92 (CC BY-SA 4.0,
// https://creativecommons.org/licenses/by-sa/4.0/), its black letters filled light; that change is shared alike.
// Sony's is Wikimedia Commons' Sony_logo.svg (public domain: "simple geometric shapes or text", trademarked), filled light.
// `above`: extra space over a logo, in px, when it sits under another; `after` overrides it under a given logo.
const LOGOS: Record<string, { name: string; logo: string; height: number; above?: number; after?: Record<string, number> }> = {
  nasa: { name: "NASA", logo: "/logos/nasa.svg", height: 30 },
  spacex: { name: "SpaceX", logo: "/logos/spacex.svg", height: 10 },
  jpl: { name: "Jet Propulsion Laboratory", logo: "/logos/jpl.svg", height: 11 },
  naa: { name: "North American Aviation", logo: "/logos/north-american.png", height: 30 },
  rocketdyne: { name: "Rocketdyne", logo: "/logos/rocketdyne.png", height: 24 },
  thiokol: { name: "Thiokol", logo: "/logos/thiokol.png", height: 14 },
  esa: { name: "European Space Agency", logo: "/logos/esa.svg", height: 16, above: 6, after: { nasa: 3 } },
  honeywell: { name: "Honeywell", logo: "/logos/honeywell.svg", height: 12 },
  invensense: { name: "InvenSense", logo: "/logos/invensense.png", height: 13 },
  polaroid: { name: "Polaroid", logo: "/logos/polaroid.svg", height: 13 },
  sony: { name: "Sony", logo: "/logos/sony.svg", height: 11 },
};
const ORGS = ["nasa"];
const LAST = ["spacex"];
const logosOf = (m: Published) => m.logos.filter((k): k is keyof typeof LOGOS => k in LOGOS)
  .map((k, i, ks) => { const o = LOGOS[k]; return { ...o, above: (i > 0 ? o.after?.[ks[i - 1]] : undefined) ?? o.above }; });
const orgRank = (m: Published) => {
  const i = ORGS.indexOf(m.logos[0]), j = LAST.indexOf(m.logos[0]);
  return j >= 0 ? ORGS.length + 1 + j : i < 0 ? ORGS.length : i;
};

// /models on the live site. Without ?probe: a grid of the published models, each spinning in its
// card. All cards draw into one shared canvas (one WebGL context however many models there are),
// and each shows its thumbnail until its model has loaded, which starts once the card is on screen.
// With ?probe=<name>: that model in the dashboard's viewer (explode, part sizes, click to focus;
// a spec's "viewer": {"explore": false} leaves only orbiting, its moving parts, the parts
// listed in "viewer.focus" and an explode of the parts listed in "viewer.explode").
// Locally (`dashboard`), /models?dashboard is the build dashboard.
export default function PublishedModels({ models, circuit, dashboard }: {
  models: Published[]; circuit: string | null; dashboard: boolean;
}) {
  const params = useSearchParams();
  if (dashboard && params.has("dashboard")) return <ModelsDashboard />;
  const asked = params.get("probe");
  const model = models.find((m) => m.probe === asked);
  if (model) {
    const probe = model.probe;
    const requested = params.get("view")?.toLowerCase();
    const initialShot = presentation(probe).views?.find(view => view.label.toLowerCase() === requested)?.label;
    return (
      <div className={styles.page}>
        <Header>
          <Link href="/models" className={styles.dim}>← models</Link>
          <span>{model.title}</span>
        </Header>
        <div className={styles.detail}>
          <div className={styles.viewCell}>
            <Viewer key={probe} probe={probe} initialShot={initialShot} initialInside={!!model.internal && requested === "inside"} title={model.title} url={`/models/${probe}.glb`} breakdown={null} stale={false} explore={model.explore} focusable={model.focus} explodable={model.explode}
              internalUrl={model.internal ? `/models/internal/${probe}.glb` : undefined} insideFlip={model.insideFlip} light={model.light} play={model.play} />
            <Logos model={model} />
            <Photos probe={probe} />
          </div>
          <Sources sources={model.sources} probe={probe} />
        </div>
      </div>
    );
  }
  // Lead with the launch pad, then the vehicles and the first circuit board.
  const card = (m: Published): CardItem => ({
    key: m.probe, href: m.page ?? `/models?probe=${m.probe}`, url: `/models/${m.grid ? "grid/" : ""}${m.probe}.glb`, title: m.title,
    cutaway: m.internal && presentation(m.probe).cutaway ? `/models/${m.probe}.inside.webp` : undefined,
    thumb: m.thumb ? `/models/${m.probe}.webp` : undefined, corner: <Logos model={m} />, pivot: m.pivot,
  });
  const OWN = ["aether"];
  const cards = models.filter((m) => m.listed && !OWN.includes(m.probe)).sort((a, b) => orgRank(a) - orgRank(b)).map(card);
  const own = models.filter((m) => OWN.includes(m.probe)).map((m) => ({
    ...card(m), poster: "/models/aether-launch/pad.webp",
  }));
  const more: CardItem[] = circuit ? [{
    key: "circuits", href: "/circuits", url: `/circuits/${circuit}.glb`, title: "My circuit experiments",
  }] : [];
  return (
    <Grid back={{ href: "/", label: "← explore" }} title="Models" rows={[[...own, ...cards, ...more]]} empty="No published models yet.">
      I built these models with my Blender harness using engineering drawings, mission records and photographs.
      Open a model to see its sources, or <Link href="/models?probe=voyager&view=record">find the Golden Record on Voyager</Link>.
    </Grid>
  );
}

// A circuit board: its blocks beside it (pick one, in the list or on the board, to focus it), then its source.
export function BoardDetail({ board }: { board: Board }) {
  const [focus, setFocus] = useState<string | null>(null);
  const [fin, setFin] = useState<number | null>(null);
  const selection = { fin, onFin: setFin, focus, onFocus: setFocus };
  const held = useRef<Held>({ q: new THREE.Quaternion(), snap: 0 });
  const block = board.blocks.find((b) => b.name === focus);
  return (
    <div className={styles.page}>
      <Header>
        <Link href="/circuits" className={styles.dim}>← circuits</Link>
        <span>{board.title}</span>
      </Header>
      <div className={styles.detail}>
        <div className={styles.viewCell}>
          <Viewer probe={board.board} url={`/circuits/${board.board}.glb`} breakdown={null} stale={false} focus={focus} onFocus={setFocus}
            held={board.finrocket ? held : undefined}>
            {board.finrocket && <ServoMarker fin={fin} focus={focus} />}
          </Viewer>
        </div>
        {board.finrocket && (
          <div className={styles.viewCell}>
            <FinRocketView data={board.finrocket} held={held} {...selection} />
          </div>
        )}
        <aside className={styles.sources}>
          {board.finrocket && <FinRocketReadout data={board.finrocket} held={held} {...selection} />}
          <div className={styles.dim}>{board.purpose}</div>
          <ol className={styles.blocks}>
            {board.blocks.map((b) => (
              <li key={b.name}>
                <button onClick={() => setFocus(b.name === focus ? null : b.name)} className={b.name === focus ? styles.active : ""}>
                  {b.name}
                </button>
                <span className={styles.dim}>{b.parts.length}</span>
              </li>
            ))}
          </ol>
          {block && (
            <table className={styles.parts}>
              <tbody>
                {block.parts.map((p) => (
                  <tr key={p.ref}><td>{p.ref}</td><td>{p.value}</td><td className={styles.dim}>{p.package}</td></tr>
                ))}
              </tbody>
            </table>
          )}
          <div className={styles.dim}>
            Design: <a href={board.source.url} target="_blank" rel="noopener noreferrer">{board.source.title}</a> by {board.source.author}, {board.source.licence}.
            Parts are KiCad&apos;s 3D library models.
          </div>
        </aside>
      </div>
    </div>
  );
}

// A flight is downloaded only if the visitor follows the link.
const apollo: [string, string][] = [['apollo11', 'Apollo 11']];
const cassini: [string, string][] = [['cassini', 'Cassini–Huygens']];
const missions: Record<string, [string, string][]> = {
  voyager: [['voyager1', 'Voyager 1'], ['voyager2', 'Voyager 2']],
  sls: [['artemis2', 'Artemis II']], orion: [['artemis2', 'Artemis II']],
  'saturn-v': apollo, columbia: apollo, eagle: apollo,
  cassini, huygens: cassini,
};

// The sources the model was built from (its spec's list), and how many of its values cite each.
function Sources({ sources, probe }: { sources: Published["sources"]; probe: string }) {
  return (
    <aside className={styles.sources}>
      {missions[probe]?.map(([id, label]) => (
        <Link key={id} href={'/?launch=' + id} prefetch={false} className={styles.launch}>Launch {label} →</Link>
      ))}
      <div className={styles.sourcesTitle}>Sources</div>
      {sources.length === 0 && <div className={styles.dim}>None listed.</div>}
      <ol>
        {sources.map((s) => (
          <li key={s.url}>
            <a href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a>
            <div className={styles.dim}>
              {s.licence ?? "licence not given"}{s.cited ? ` · ${s.cited} ${s.cited === 1 ? "value" : "values"}` : ""}
            </div>
          </li>
        ))}
      </ol>
    </aside>
  );
}

// A card in a grid: its model spinning (its thumbnail until then), a title, and a corner (logos).
export type CardItem = { key: string; href: string; url: string; title: string; poster?: string; cutaway?: string; thumb?: string; corner?: React.ReactNode; pivot?: [number, number, number] | null };

// A page of cards (/models, /circuits): the header, the intro in green, then the cards, each row of
// `rows` starting a new line of the grid.
export function Grid({ back, title, rows, empty, children }: {
  back: { href: string; label: string }; title: string; rows: CardItem[][]; empty: string; children: React.ReactNode;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const [spin, setSpin] = useState(true);
  useEffect(() => {
    const q = window.matchMedia("(prefers-reduced-motion: reduce)");
    const set = () => setSpin(!q.matches);
    set();
    q.addEventListener("change", set);
    return () => q.removeEventListener("change", set);
  }, []);
  const groups = rows.filter((r) => r.length);
  return (
    <div className={styles.page}>
      <Header>
        <Link href={back.href} className={styles.dim}>{back.label}</Link>
        <span>{title}</span>
      </Header>
      <p className={styles.intro}><span>{children}</span></p>
      <div className={styles.gridArea}>
        <div ref={scroller} className={styles.cards}>
          {groups.length === 0 && <div className={styles.empty}>{empty}</div>}
          {groups.map((row, i) => [
            i > 0 && <div key={`break${i}`} className={styles.rowBreak} />,
            ...row.map((c) => c.poster ? (
              <Link key={c.key} href={c.href} className={styles.feature}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={c.poster} alt="" width={1440} height={720} />
                <span>{c.title} · Lunar mass driver ↗</span>
              </Link>
            ) : c.cutaway ? (
              <div key={c.key} className={styles.cutawayCard}>
                <Card item={c} spin={spin} root={scroller} />
                <Link href={`/models?probe=${c.key}&view=inside`} className={styles.cutaway} aria-label={`Inside ${c.title}`}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={c.cutaway} width={72} height={72} alt="" loading="lazy" />
                  Inside ↗
                </Link>
              </div>
            ) : <Card key={c.key} item={c} spin={spin} root={scroller} />),
          ])}
        </div>
        <Canvas style={{ position: "absolute", inset: 0, pointerEvents: "none" }} dpr={[1, 2]} gl={{ alpha: true, antialias: true }}>
          <View.Port />
        </Canvas>
      </div>
    </div>
  );
}

function Card({ item, spin, root }: { item: CardItem; spin: boolean; root: React.RefObject<HTMLDivElement | null> }) {
  const card = useRef<HTMLAnchorElement>(null);
  const [seen, setSeen] = useState(false); // on screen at least once: load the model
  const [ready, setReady] = useState(false);
  const hover = useRef(false);
  useEffect(() => {
    const el = card.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } },
      { root: root.current, rootMargin: "200px" });
    io.observe(el);
    return () => io.disconnect();
  }, [root]);
  return (
    <Link ref={card} href={item.href} className={styles.card}
      onPointerEnter={() => (hover.current = true)} onPointerLeave={() => (hover.current = false)}>
      {item.thumb && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={item.thumb} alt="" className={`${styles.thumb} ${ready ? styles.thumbGone : ""}`} />
      )}
      <View className={styles.cardView}>
        <PerspectiveCamera makeDefault fov={FOV} />
        {seen && <StudioLights rim={presentation(item.key).rim} steel={isStage(item.key)} />}
        {seen && (
          <Suspense fallback={null}>
            <Spinning probe={item.key} url={item.url} pivot={item.pivot ?? null} spin={spin} hover={hover} onReady={() => setReady(true)} />
          </Suspense>
        )}
      </View>
      <span className={styles.cardTitle}>{item.title}</span>
      {item.corner}
    </Link>
  );
}

// Who built it, as a column in the top right corner (cards and the detailed view).
function Logos({ model }: { model: Published }) {
  return (
    <span className={styles.cardLogos}>
      {logosOf(model).map((o) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img key={o.logo} src={o.logo} alt={o.name} title={o.name} style={{ height: o.height, marginTop: o.above }} />
      ))}
    </span>
  );
}

// The vehicle's famous photos (photos.ts), a column in the bottom left corner going up, edge to edge.
function Photos({ probe }: { probe: string }) {
  const photos = PHOTOS[probe];
  if (!photos) return null;
  return (
    <div className={styles.photoColumn} style={{ "--photos": photos.length } as React.CSSProperties}>
      {photos.map((p) => (
        // eslint-disable-next-line @next/next/no-img-element
        <img key={p.slug} src={`/models/photos/${probe}/${p.slug}-thumb.jpg`} alt={p.title} />
      ))}
    </div>
  );
}

// Turn about the subject in the opening shot. Long booms can extend past the card.
function Spinning({ probe, url, pivot, spin, hover, onReady }: {
  probe: string; url: string; pivot: [number, number, number] | null; spin: boolean; hover: React.RefObject<boolean>; onReady: () => void;
}) {
  const gltf = useGLTF(url, "/draco/");
  const scene = useMemo(() => gltf.scene.clone(true), [gltf.scene]);
  const { target: centre, dir, dist } = useMemo(() => {
    const sphere = new THREE.Box3().setFromObject(scene).getBoundingSphere(new THREE.Sphere());
    const view = presentation(probe);
    if (pivot && !view.target) {
      sphere.radius += sphere.center.distanceTo(new THREE.Vector3(...pivot));
      sphere.center.set(...pivot);
    }
    return compose(view, sphere, FOV, 1);
  }, [probe, scene, pivot]);
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  useEffect(() => {
    camera.position.copy(centre).addScaledVector(dir, dist);
    camera.near = dist / 100;
    camera.far = dist * 10;
    camera.lookAt(centre);
    camera.updateProjectionMatrix();
  }, [camera, centre, dir, dist]);
  useEffect(onReady, [onReady]);
  const turn = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    if (spin && !hover.current && turn.current) turn.current.rotation.y += (dt * 2 * Math.PI) / TURN_SECONDS;
  });
  return (
    <group position={centre} ref={turn}>
      <primitive object={scene} position={centre.clone().negate()} />
    </group>
  );
}
