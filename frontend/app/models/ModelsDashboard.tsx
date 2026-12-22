"use client";

import { Component, ReactNode, Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Canvas, ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { OrbitControls, useGLTF } from "@react-three/drei";
import { isExhibit, packExhibit } from "./batches";
import SLSBells from "./SLSBells";
import { BayDoors, NightLighting, Propellers, bayView } from "./ExhibitMotion";
import { installedPart, inspectionGap, interfaceHeight, isStage, packStage } from "./stack";
import { engineAt, engineFrame, InstalledEngine } from "./InstalledEngine";
import { compose, presentation } from "./presentation";
import RingBeams from "./RingBeams";
import StudioLights from "./StudioLights";
import styles from "./models.module.css";
import type { Held } from "../circuits/finrocket/FinRocket";
import { tagged, within, groupOf, blenderSize, m2 } from "./parts";
import type { Channel } from "./Trinitron";
import type { Signal } from "./voyager";

const VoyagerPanel = lazy(() => import("./VoyagerPanel"));
const SignalPath = lazy(() => import("./SignalPath"));
const Trinitron = lazy(() => import("./Trinitron"));
const Sweep = lazy(() => import("./Trinitron").then(m => ({ default: m.Sweep })));
type Receiver = { powered: boolean; channel: Channel; power(): void; tune(): void };

type Check = { name: string; ok: boolean; measured: number | null; expected: number; unit: string; detail?: string; source?: string | null };
type Build = {
  started: number; ok?: boolean; error?: string; seconds?: number; checks?: Check[];
  sheet?: string; glb?: string; glb_internal?: string; grid_m?: Record<string, number>; size_m?: number[];
  history?: string[]; baseline?: { diff: number; changed: boolean } | null; approved?: number;
  closeups?: string[];
  details?: { reviewed: boolean; changed: string[] };
  preview?: { at: number; bytes: number };
};
type Probe = {
  name: string; title: string; fixture: boolean; note: string | null;
  kind?: "circuit"; // a /circuit board (scripts/circuit/build.py): no sheet, its blocks instead
  sources: { title?: string; url?: string }[]; referenceModel: { url?: string; note?: string } | null;
  insideFlip?: string | null; // the spec's "viewer": {"inside_flip": "x"}: Internal turns the model over
  light?: string[]; // the spec's "viewer": {"light": [...]}: inside groups drawing the light, shown by the Light button
  play?: Play | null; // the spec's "viewer": {"play": {...}}: a button that plays the model's animation
  // Each git worktree that has this probe, newest build first (app/api/models/[...path]/route.ts).
  worktrees: Source[];
  // Never approved: null. Else what changed since approve (scripts/blender/lib/published.py).
  published: { own: string[]; shared: string[] } | null;
};
// out/<probe>/ref/explode.json, written by `run.py explode` (the reference split into our parts).
type Breakdown = {
  build_started: number | null;
  families: Record<string, { ref: { pieces: number; size: number[] } | null; centre_offset?: number[]; ours: { size: number[] } }>;
};
// `working`: that worktree has changes to the probe's own files (someone is working on it there).
type Source = { worktree: string; label: string; branch: string | null; working: boolean; build: Build | null; refs: string[] };
type Current = { probe: string; step: string; state: string; message: string | null; session: string; at: number; worktree: string; label: string };
type Status = { updated: number | null; current: Current | null; probes: Probe[] };

const STEPS = ["spec", "model", "checks", "render", "export", "done"];
const SELECTED_KEY = "models-dashboard-probe";
const file = (worktree: string, rel: string, v?: number) => `/api/models/file/${worktree}/${rel}${v ? `?v=${v}` : ""}`;

function ago(t: number, now: number) {
  const s = Math.max(0, Math.round(now / 1000 - t));
  return s < 60 ? `${s}s ago` : s < 3600 ? `${Math.round(s / 60)}m ago` : `${Math.round(s / 3600)}h ago`;
}

// A unit is one node that moves when exploding: an assembly's outermost node (its parent
// is in another assembly or is the scene), or a top-level node of an untagged model.
type Unit = { release?: THREE.Vector3; node: THREE.Object3D; rest: THREE.Vector3; group: string; local: THREE.Vector3 };
type Part = { group: string; meshes: THREE.Mesh[] };

// Each group is pushed away from the core (the assembly tagged core, else "bus", else the
// largest group): a fixed step plus a share of its distance, capped so parts stay in view.
function useParts(scene: THREE.Object3D, probe: string) {
  return useMemo(() => {
    scene.updateMatrixWorld(true);
    const parts = new Map<string, Part>();
    const boxes = new Map<string, THREE.Box3>();
    let core: string | null = null;
    const within = new Map<string, string>(); // assembly -> its nested set (a probe's shield, module, cover)
    const inside = new Set<string>(); // inside parts seen through an opening (parts.assembly(inside=True))
    scene.traverse((o) => {
      if (o.userData.core && typeof o.userData.assembly === "string") core = o.userData.assembly;
      if (typeof o.userData.within === "string" && typeof o.userData.assembly === "string") within.set(o.userData.assembly, o.userData.within);
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      // Parts share materials ("black" etc.): give each mesh its own so a highlight stays on one part.
      m.material = Array.isArray(m.material) ? m.material.map((x) => x.clone()) : m.material.clone();
      const g = groupOf(m, scene);
      if (tagged(m)?.userData.inside) inside.add(g);
      const p = parts.get(g) ?? { group: g, meshes: [] };
      p.meshes.push(m);
      parts.set(g, p);
      const box = boxes.get(g) ?? new THREE.Box3();
      boxes.set(g, box.union(new THREE.Box3().setFromObject(m)));
    });
    let largest = "", size = -1;
    for (const [g, b] of boxes) { const l = b.getSize(new THREE.Vector3()).length(); if (l > size) { size = l; largest = g; } }
    const centreGroup: string = core ?? (boxes.has("bus") ? "bus" : largest);
    const coreBox = boxes.get(centreGroup) ?? new THREE.Box3().setFromObject(scene);
    const centre = coreBox.getCenter(new THREE.Vector3());
    const step = coreBox.getSize(new THREE.Vector3()).length() * 1.0;
    const reach = new THREE.Box3().setFromObject(scene).getBoundingSphere(new THREE.Sphere()).radius * 1.1;
    const offsets = new Map<string, THREE.Vector3>();
    const pushOf = (box: THREE.Box3) => {
      const d = box.getCenter(new THREE.Vector3()).sub(centre);
      const len = d.length();
      if (len < 1e-6) return new THREE.Vector3();
      // Keep exploded parts near the assembled model's bounds so they stay in view.
      const push = Math.min(step + Math.min(len, step * 2) * 0.8, Math.max(reach - len, step * 0.3));
      return d.normalize().multiplyScalar(push);
    };
    const sets = new Map<string, string[]>();
    for (const [g, box] of boxes) {
      const s = within.get(g);
      if (s && g !== centreGroup) { sets.set(s, [...(sets.get(s) ?? []), g]); continue; }
      offsets.set(g, g === centreGroup ? new THREE.Vector3() : pushOf(box));
    }
    // A nested set (parts.assembly(..., within=...)) moves out as one group, then its members
    // spread along their own line (through the two centres farthest apart, pointing away from
    // the core), a member's length apart plus a margin, so the parts inside come out.
    for (const members of sets.values()) {
      const all = new THREE.Box3();
      for (const g of members) all.union(boxes.get(g)!);
      const base = pushOf(all);
      const out = all.getCenter(new THREE.Vector3()).sub(centre).normalize();
      const centres = members.map((g) => boxes.get(g)!.getCenter(new THREE.Vector3()));
      let dir = out.clone(), far = 0;
      for (const a of centres) for (const b of centres) {
        const d = b.clone().sub(a);
        if (d.length() > far) { far = d.length(); dir = d; }
      }
      dir = far > 1e-3 ? dir.normalize() : out;
      if (dir.dot(out) < 0) dir.negate();
      const along = (g: string) => boxes.get(g)!.getCenter(new THREE.Vector3()).dot(dir);
      const span = (g: string) => {
        const s = boxes.get(g)!.getSize(new THREE.Vector3());
        return s.x * Math.abs(dir.x) + s.y * Math.abs(dir.y) + s.z * Math.abs(dir.z);
      };
      const gap = Math.max(...members.map(span)) * 1.25;
      [...members].sort((a, b) => along(a) - along(b)).forEach((g, i, list) =>
        offsets.set(g, base.clone().addScaledVector(dir, gap * (i - (list.length - 1) / 2))));
    }
    if (probe === "voyager" && boxes.has("recorder")) {
      offsets.clear();
      for (const [name, box] of boxes) {
        if (name === "structure") continue;
        const radial = box.getCenter(new THREE.Vector3()).setY(0).setLength(.44);
        offsets.set(name, name === "tank" ? new THREE.Vector3(0, .42, 0) : radial.setY(.22));
      }
    }
    if (probe === "voyager" && boxes.has("rtg_1")) {
      // Keep the cameras together on their platform and separate the three
      // collinear generators along the truss, where a radial spread overlaps.
      offsets.clear();
      for (const name of boxes.keys()) {
        let delta: number[] | undefined;
        if (name === "hga" || name.startsWith("feed")) delta = [0, 1.46, 0];
        if (name === "bus_blanket") delta = [0, .54, 0];
        if (name === "golden_record") delta = [1.18, 0, 0];
        if (name.startsWith("under_") || name === "bus_bottom_plate") delta = [0, -.94, 0];
        if (name === "science_boom") delta = [0, 0, -.52];
        if (name.startsWith("scan_")) delta = [0, 0, -1.24];
        if (name === "rtg_boom") delta = [0, 0, .38];
        if (/^rtg_[123]$/.test(name)) delta = [0, 0, .38 + Number(name.at(-1)) * .37];
        if (delta) offsets.set(name, new THREE.Vector3().fromArray(delta));
      }
    }
    if (probe === "huygens") {
      // Both covers slide along the entry axis. An offset inferred from their
      // asymmetric fittings drifts sideways and obscures the descent module.
      offsets.set("back_cover", new THREE.Vector3(0, 1.27, 0));
      offsets.set("front_shield", new THREE.Vector3(0, -1.27, 0));
    }
    if (probe === "eagle") {
      // Keep the landing gear planted. Both stages use the same glTF world frame.
      offsets.clear();
      offsets.set("Ascent stage", new THREE.Vector3(0, 3.8, 0));
    }
    if (probe === "saturn-v") {
      // Exploded display spacing in metres along the thrust axis. Clear both
      // sets of J-2 bells. Keep the Apollo stack on S-IVB and the taper on S-II.
      offsets.clear();
      offsets.set("sii_interstage", new THREE.Vector3(0, 4, 0));
      offsets.set("sii", new THREE.Vector3(0, 15, 0));
      for (const group of ["sivb", "sla", "csm", "les"]) offsets.set(group, new THREE.Vector3(0, 27, 0));
    }
    if (probe === "sls") {
      // Spread the solids along their attachment axis, then open up the
      // adapter around Orion. Give the RL10 room to clear the core's cone.
      offsets.clear();
      offsets.set("srb_l", new THREE.Vector3(-9, 0, 0));
      offsets.set("srb_r", new THREE.Vector3(9, 0, 0));
      offsets.set("icps", new THREE.Vector3(0, 13, 0));
      offsets.set("orion", new THREE.Vector3(0, 20, 0));
      offsets.set("las", new THREE.Vector3(0, 28, 0));
      offsets.set("panel_a", new THREE.Vector3(0, 20, 15));
      offsets.set("panel_b", new THREE.Vector3(13, 20, -7.5));
      offsets.set("panel_c", new THREE.Vector3(-13, 20, -7.5));
    }
    // Units, and each unit's offset in its parent's frame, less what it inherits from an
    // ancestor unit that moves too.
    const units: Unit[] = [];
    const zero = new THREE.Vector3();
    const visit = (o: THREE.Object3D, inherited: THREE.Vector3) => {
      for (const c of o.children) {
        const g = c.userData.assembly as string | undefined;
        const outer = typeof g === "string" ? g !== (tagged(o)?.userData.assembly) : o === scene;
        if (!outer) { visit(c, inherited); continue; }
        const group = typeof g === "string" ? g : groupOf(c, scene);
        const want = offsets.get(group) ?? zero;
        const world = want.clone().sub(inherited);
        const inv = new THREE.Matrix3().setFromMatrix4(o.matrixWorld).invert();
        // Huygens first travels as a single assembly along its mounting axis.
        const release = probe === "cassini" && within.get(group) === "huygens"
          ? new THREE.Vector3(1.2, 0, 0).applyMatrix3(inv) : undefined;
        units.push({ node: c, release, rest: c.position.clone(), group, local: world.applyMatrix3(inv) });
        visit(c, want);
      }
    };
    visit(scene, zero);
    return { parts: [...parts.values()], units, offsets, boxes, centre, inside };
  }, [scene, probe]);
}

const ROUTED = new THREE.Color("#033f1b");
const HIGHLIGHT = new THREE.Color("#1d4f66");
const FADED = 0.12; // opacity of the other parts while one is focused
const GHOSTED = 0.04; // opacity of the outside while the inside is shown
const HOVER_FADED = 0.35; // a faded part under the pointer
const smooth = (t: number) => t * t * (3 - 2 * t);

type Controls = THREE.EventDispatcher<{ start: object }> & { target: THREE.Vector3; update: () => void };

type TVMount = { pan: boolean; tilt: boolean; toggle: (axis: "pan" | "tilt") => void };

// Frames the model once it loads: camera on a fixed three-quarter line, as far as its
// bounding sphere needs, orbiting the core's centre (the body, not the middle of a long
// boom). Explodes on `exploded`: every part, or without explore only the spec's listed ones
// ("viewer": {"explode": [...]}); the rest stay in place.
// A clicked part (`focus`) gets the camera: it flies in keeping the current viewing direction
// and centres on the part, and every other part fades. Any drag or scroll ends the flight, and
// from then on the camera moves freely; clearing the focus only clears the fade.
// `ghost`: the outside while the inside is shown: every part faded and unclickable except the
// inside parts seen through an opening (`inside` in the glTF extras), which stay solid.
// `inner`: a model's inside parts (internal.glb): no framing of its own on load, the camera
// flies to them instead.
// `hide`: groups not drawn (the light paths while the Light button is off).
// `playStart`: when the model's animation was started (performance.now()), or null: at rest. Every
// clip in the file plays once from then and holds its end; a mesh with "fade_out": [t0, t1] in its
// extras fades away between those times (a print developing); one with "show_from": t is hidden at
// rest and appears t seconds into the play (a TV's phosphor lighting as the beam passes).
// `onEnd`: called once when a play reaches the end of the longest clip or fade.
// `playPart`: the part that starts the animation when clicked (`onPlay`), the camera's shutter button.
function Model({ probe, signal, mount, night, spinning = false, receiver, shot, released, selected, inspect, url, title, exploded, focus, setFocus, onLabel, onReady, explore = true, focusable = NONE, explodable = NO_PARTS, ghost = false, inner = false, hide = NO_PARTS, playStart = null, playPart = null, onPlay, onEnd }: {
  probe: string; signal?: Signal; mount?: TVMount; night?: boolean; spinning?: boolean; receiver?: Receiver; shot?: string; released?: boolean; selected?: string; inspect?: (name?: string) => void; url: string; title?: string; exploded: boolean; focus: string | null; setFocus: (f: string | null) => void; explore?: boolean;
  focusable?: Focusable[]; explodable?: string[]; ghost?: boolean; inner?: boolean; hide?: string[]; playStart?: number | null; playPart?: string | null; onPlay?: () => void; onEnd?: () => void;
  onLabel: (label: { name: string; size: THREE.Vector3 } | null) => void; onReady?: () => void;
}) {
  const gltf = useGLTF(url, "/draco/"); // compressed models (the /circuit boards) decode with the copy in public/draco
  // A copy per mount (geometry is shared): explode, fades and Suspense hiding change the
  // objects, and useGLTF's cached scene is reused by the next mount and the /models grid.
  // The dashboard needs the individual parts for labels and exploded views.
  const stage = isStage(probe) && !explore;
  const exhibit = isExhibit(probe) && url.startsWith("/models/");
  const demand = stage || exhibit;
  const scene = useMemo(() => stage ? packStage(gltf.scene) : exhibit ? packExhibit(gltf.scene, probe)
    : gltf.scene.clone(true), [stage, exhibit, probe, gltf.scene]);
  const stack = isStage(probe) && shot === "Full stack";
  const companion = useRef<THREE.Group>(null);
  const invalidate = useThree(s => s.invalidate);
  useEffect(() => () => {
    if (demand) scene.traverse(o => {
      if (o instanceof THREE.Mesh) {
        o.geometry.dispose();
        // useParts gives each mesh its own copy of the material.
        o.material.dispose();
      }
    });
  }, [scene, demand]);
  const { parts, units, boxes, offsets, inside: seen } = useParts(scene, probe);
  const readyRef = useRef(onReady);
  readyRef.current = onReady;
  useEffect(() => { readyRef.current?.(); }, [scene]);
  const [hover, setHover] = useState<string | null>(null);
  const reduced = useMemo(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches, []);
  const hinges = useHinges(scene, (!!receiver || exhibit) && reduced, demand);
  const pan = mount?.pan, tilt = mount?.tilt;
  useEffect(() => {
    if (pan === undefined || tilt === undefined) return;
    hinges.set("gcta_pan", pan);
    hinges.set("gcta_tilt", tilt);
    invalidate();
  }, [hinges, invalidate, pan, tilt]);
  const channel = receiver?.channel;
  useEffect(() => {
    if (channel) hinges.set("channel_dial", channel === 9);
  }, [hinges, channel]);
  // Without explore, only the spec's listed parts ("viewer": {"focus": [...]}) can be focused, and a
  // click anywhere else on the model focuses the whole model (WHOLE).
  const canFocus = (g: string) => ghost ? seen.has(g) : explore || g === WHOLE || focusable.some((f) => f.part === g);
  const whole = focus === WHOLE;
  const t = useRef(0);
  const travel = useRef(0);
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const controls = useThree((s) => s.controls) as unknown as Controls | null;
  const gl = useThree((s) => s.gl);
  // Sharpest texture filtering the GPU offers: the default blurs textures seen at an angle.
  useEffect(() => {
    const max = gl.capabilities.getMaxAnisotropy();
    gltf.scene.traverse((o) => {
      const mats = (o as THREE.Mesh).material;
      for (const m of (Array.isArray(mats) ? mats : mats ? [mats] : []) as THREE.MeshStandardMaterial[]) {
        for (const tex of [m.map, m.normalMap, m.roughnessMap, m.metalnessMap]) {
          if (tex && tex.anisotropy !== max) { tex.anisotropy = max; tex.needsUpdate = true; }
        }
      }
    });
  }, [gltf.scene, gl]);
  const homeNear = useRef(0.01);
  const homeDist = useRef(1);
  // Boxes are in the model's own frame (as loaded); `box` too. The flight turns them into the
  // world's with the parents' transform, so a model turned over (FlipGroup) is flown to right.
  const flight = useRef<{ dir: THREE.Vector3; box?: THREE.Box3; home?: boolean } | null>(null);
  const sphere = useMemo(() => new THREE.Box3().setFromObject(scene).getBoundingSphere(new THREE.Sphere()), [scene]);
  const aspect = useThree((s) => s.size.width / Math.max(1, s.size.height));
  const opening = presentation(probe);
  const detail = inner ? undefined : opening.views?.find(v => v.label === shot);
  const preset = inner ? opening.sections?.find(v => v.label === shot) ?? opening.interior : detail;
  const separation = released ? opening.released : !inner && exploded && (!isStage(probe) || stack) ? opening.separated : undefined;
  const engine = useMemo(() => selected ? engineAt(gltf.scene, selected) : null, [gltf.scene, selected]);
  const frame = compose(engine ? engineFrame(engine) : separation ?? preset ?? opening, sphere, camera.fov, aspect);
  const station = detail?.station;
  if (station) frame.dist = station.distance;
  useEffect(() => {
    if (!station) return;
    const half = THREE.MathUtils.degToRad(station.fov) / 2;
    camera.zoom = Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) / Math.tan(half)
      * THREE.MathUtils.clamp(aspect, 0.56, 1);
    camera.updateProjectionMatrix();
    return () => { camera.zoom = 1; camera.updateProjectionMatrix(); };
  }, [camera, aspect, station]);
  const previousAspect = useRef<number | null>(null);

  useEffect(() => {
    // The distance that frames the whole model: zoom and flight limits scale with it, so a 4 mm
    // chip works the same as a 40 m spacecraft.
    const fov = THREE.MathUtils.degToRad(camera.fov) * Math.min(1, camera.aspect);
    const dist = (sphere.radius * 1.15) / Math.sin(fov / 2);
    const old = previousAspect.current;
    previousAspect.current = aspect;
    if (old && old !== aspect && controls) {
      // Preserve the current orbit, pan and magnification through rotation.
      // Only the active scene may move the shared camera.
      if (ghost) return;
      const scale = (width: number) => Math.sin(Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) * Math.min(1, width)));
      const ratio = station ? 1 : scale(old) / scale(aspect);
      camera.position.sub(controls.target).multiplyScalar(ratio).add(controls.target);
      camera.far = dist * 10;
      homeNear.current *= ratio;
      homeDist.current *= ratio;
      camera.updateProjectionMatrix();
      controls.update();
      return;
    }
    if (inner && probe !== "voyager") {
      homeNear.current = dist / 100;
      homeDist.current = dist;
      // Fly from wherever the camera is to the whole inside, keeping the viewing direction.
      const box = new THREE.Box3();
      for (const b of boxes.values()) box.union(b);
      if (controls) flight.current = preset ? { dir: frame.dir, home: true }
        : { dir: camera.position.clone().sub(controls.target).normalize(), box };
      return;
    }
    camera.position.copy(frame.target).addScaledVector(frame.dir, frame.dist);
    camera.near = frame.dist / 100;
    homeNear.current = camera.near;
    homeDist.current = frame.dist;
    camera.far = dist * 10;
    camera.updateProjectionMatrix();
    if (controls) { controls.target.copy(frame.target); controls.update(); }
    else camera.lookAt(frame.target);
  }, [scene, camera, controls, aspect, inner]); // eslint-disable-line react-hooks/exhaustive-deps

  // Focusing a part starts a flight to it, and clearing the focus one back to the whole model
  // (the framing it loaded with, from the current side); any drag or scroll ends it.
  const focused = useRef<string | null>(null);
  useEffect(() => {
    const was = focused.current;
    focused.current = focus;
    if (!controls || (!focus && !was)) return;
    flight.current = { dir: camera.position.clone().sub(controls.target).normalize(), home: (!focus || focus === WHOLE) && !ghost && (!inner || !!preset) };
  }, [focus]); // eslint-disable-line react-hooks/exhaustive-deps
  // Explode and Assemble move a focused part: the camera follows it there.
  useEffect(() => {
    if (focus && focus !== WHOLE && controls) flight.current = { dir: camera.position.clone().sub(controls.target).normalize() };
  }, [exploded]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!controls) return;
    const stop = () => { flight.current = null; };
    controls.addEventListener("start", stop);
    return () => controls.removeEventListener("start", stop);
  }, [controls]);

  // An explicit shot resets orientation too, even after free orbit. The interior
  // has its own fit. On closing it restore the exterior instead of leaving it clipped.
  const previous = useRef({ shot, ghost, selected, separation, station });
  useEffect(() => {
    const moved = previous.current.shot !== shot || previous.current.ghost !== ghost || previous.current.selected !== selected || previous.current.separation !== separation;
    // Cut straight to and from enclosed spaces. An orbital flight would pass
    // through the skin and across the instrument panel.
    const cut = station || previous.current.station;
    previous.current = { shot, ghost, selected, separation, station };
    if (cut && controls && moved && !ghost) {
      flight.current = null;
      controls.target.copy(frame.target);
      camera.position.copy(frame.target).addScaledVector(frame.dir, frame.dist);
      controls.update();
      return;
    }
    if (!ghost && controls && moved && (!focus || whole)) flight.current = { dir: frame.dir, home: true };
  }, [shot, ghost, inner, controls, selected, separation]); // eslint-disable-line react-hooks/exhaustive-deps

  // With on-demand rendering, keep drawing until the camera settles.
  useEffect(() => { if (demand) invalidate(); }, [demand, invalidate, controls, shot, exploded, selected, focus, hover, aspect, signal]);
  // A focused part that isn't in this build (renamed or removed) clears the focus.
  // (Not while the inside is shown: the outside and inside files share one focus.)
  useEffect(() => { if (focus && focus !== WHOLE && !boxes.has(focus) && !ghost && !inner) setFocus(null); }, [focus, boxes, setFocus, ghost, inner]);

  useEffect(() => {
    // Fade every other part; restore when the focus clears.
    for (const p of parts) for (const m of p.meshes) {
      for (const mat of (Array.isArray(m.material) ? m.material : [m.material]) as THREE.MeshStandardMaterial[]) {
        if (mat.userData.restOpacity === undefined) {
          mat.userData.restOpacity = mat.opacity;
          mat.userData.restTransparent = mat.transparent;
        }
        const ghosted = ghost && !seen.has(p.group);
        const fade = ghosted || (!!focus && !whole && p.group !== focus);
        mat.transparent = fade || mat.userData.restTransparent;
        mat.opacity = ghosted ? GHOSTED : fade ? FADED : mat.userData.restOpacity;
        // See-through surfaces (a glass block) don't hide what's behind them (a glow inside it).
        mat.depthWrite = !fade && !mat.userData.restTransparent;
        // The drawing is a section through the optical train. Keep it visible
        // through the mirrors and baffle, which would otherwise hide the focus.
        if (inner && probe === "hubble" && p.group === "light_path") {
          mat.depthWrite = mat.depthTest = false;
          mat.transparent = true;
          m.renderOrder = 10;
        }
        mat.needsUpdate = true;
      }
    }
  }, [focus, parts, ghost, seen, inner, probe]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    for (const p of parts) for (const m of p.meshes) {
      // The driver boards occlude the electron gun from both sides. In the
      // Tube study, expose the tube, gun and sweep without moving any hardware.
      const tube = probe === "kv1310" && inner && shot === "Tube";
      const off = tube && !["picture_tube", "beams", "electron_gun", "yoke", "aperture_grille", "phosphor", "phosphor_glow", "neck_magnets"].includes(p.group);
      if (m.userData.show_from === undefined) m.visible = !off && !hide.includes(p.group);
    }
  }, [parts, hide, shot, probe, inner]);

  // The animation: both files (outside and inside) follow the same start time, so they stay in
  // step, and the inside joins at the right moment when it's opened mid-way.
  const mixer = useMemo(() => new THREE.AnimationMixer(scene), [scene]);
  const actions = useMemo(() => gltf.animations.map((c) => {
    const a = mixer.clipAction(c);
    a.setLoop(THREE.LoopOnce, 1);
    a.clampWhenFinished = true;
    return a;
  }), [mixer, gltf.animations]);
  const fades = useMemo(() => {
    const fs: { mesh: THREE.Mesh; t0: number; t1: number }[] = [];
    // On the node: the published (compressed) files hold each mesh in a child node of its own.
    scene.traverse((o) => {
      const f = o.userData.fade_out;
      if (Array.isArray(f) && f.length === 2) o.traverse((m) => { if ((m as THREE.Mesh).isMesh) fs.push({ mesh: m as THREE.Mesh, t0: f[0], t1: f[1] }); });
    });
    return fs;
  }, [scene]);
  const shows = useMemo(() => {
    const ss: { node: THREE.Object3D; t: number }[] = [];
    scene.traverse((o) => { if (typeof o.userData.show_from === "number") ss.push({ node: o, t: o.userData.show_from }); });
    for (const { node } of ss) node.visible = false;
    return ss;
  }, [scene]);
  // A mesh with "parallax": [shown, slide] in its extras (a viewfinder's view) shows that share
  // of its picture, slid with the viewing angle as a distant scene would be: the eye to the
  // right sees more of the left. Its picture's u runs along the mesh's x, v along y (glTF axes),
  // and it faces +z.
  useEffect(() => {
    const meshes: [THREE.Mesh, number[]][] = [];
    scene.traverse((o) => {
      const px = o.userData.parallax; // on the node, as fade_out
      if (Array.isArray(px) && px.length === 2) o.traverse((m) => { if ((m as THREE.Mesh).isMesh) meshes.push([m as THREE.Mesh, px]); });
    });
    for (const [mesh, px] of meshes) {
      for (const mat of [mesh.material].flat() as THREE.Material[]) {
        mat.onBeforeCompile = (sh) => {
          sh.vertexShader = sh.vertexShader.replace("#include <uv_vertex>", `#include <uv_vertex>
            {
              vec3 wp = (modelMatrix * vec4(position, 1.0)).xyz;
              vec3 d = normalize(wp - cameraPosition);
              vec3 U = normalize(mat3(modelMatrix) * vec3(1.0, 0.0, 0.0));
              vec3 V = normalize(mat3(modelMatrix) * vec3(0.0, 1.0, 0.0));
              vec3 N = normalize(mat3(modelMatrix) * vec3(0.0, 0.0, 1.0));
              float into = max(dot(d, -N), 0.2);
              vec2 tilt = clamp(vec2(dot(d, U), dot(d, V)) / into, -1.0, 1.0);
              vec2 uv0 = vec2(0.5) + (uv - vec2(0.5)) * ${Number(px[0]).toFixed(4)};
              vec2 slid = clamp(uv0 + tilt * ${Number(px[1]).toFixed(4)}, 0.0, 1.0);
              #ifdef USE_MAP
                vMapUv = slid;
              #endif
              #ifdef USE_EMISSIVEMAP
                vEmissiveMapUv = slid;
              #endif
            }`);
        };
        mat.needsUpdate = true;
      }
    }
  }, [scene]);
  const playing = useRef(false);
  const ended = useRef(false);
  useEffect(() => { ended.current = false; }, [playStart]);
  useFrame(() => {
    if (!actions.length && !fades.length && !shows.length) return;
    if (playStart === null) {
      if (!playing.current) return;
      playing.current = false;
      mixer.stopAllAction(); // back to the exported pose
      for (const { mesh } of fades) for (const mat of [mesh.material].flat() as THREE.Material[]) { mat.opacity = 1; mat.transparent = false; mat.depthWrite = true; }
      for (const { node } of shows) node.visible = false;
      return;
    }
    playing.current = true;
    const e = (performance.now() - playStart) / 1000;
    for (const a of actions) { a.play(); a.paused = true; a.time = Math.min(e, a.getClip().duration); }
    mixer.update(0);
    for (const { node, t } of shows) node.visible = e >= t;
    for (const { mesh, t0, t1 } of fades) {
      const k = 1 - Math.min(1, Math.max(0, (e - t0) / (t1 - t0)));
      for (const mat of [mesh.material].flat() as THREE.Material[]) { mat.transparent = true; mat.opacity = k; mat.depthWrite = k > 0.99; }
    }
    if (!ended.current && e >= Math.max(0, ...actions.map((a) => a.getClip().duration), ...fades.map((f) => f.t1))) {
      ended.current = true;
      onEnd?.();
    }
  });

  useFrame((_, dt) => {
    // The first frame after an idle spell includes the time spent at rest.
    if (demand) dt = Math.min(dt, 1 / 12);
    const goal = exploded ? 1 : 0;
    if (reduced || Math.abs(goal - t.current) < 1e-4) { t.current = goal; } else t.current += (goal - t.current) * Math.min(1, dt * 5);
    if (demand && t.current !== goal) invalidate();
    const k = smooth(t.current);
    // Open a display gap about the staging plane. Keep the
    // selected vehicle fixed so its part coordinates never change.
    if (companion.current) {
      companion.current.position.y = (probe === "superheavy" ? 1 : -1) * (interfaceHeight + inspectionGap * k);
    }
    // While the model's animation plays, it places the parts.
    travel.current = THREE.MathUtils.damp(travel.current, released ? 1 : 0, 6, reduced ? 10 : dt);
    if (playStart === null) for (const u of units) {
      u.node.position.copy(u.rest).addScaledVector(u.local, !stack && (explore || explodable.includes(u.group)) ? k : 0);
      if (u.release) u.node.position.addScaledVector(u.release, smooth(travel.current));
    }
    if (ghost) { flight.current = null; return; }
    const parent = scene.parent?.matrixWorld ?? new THREE.Matrix4();
    const localBox = flight.current?.box ?? (focus ? boxes.get(focus) : undefined);
    const flyBox = localBox?.clone().applyMatrix4(parent);
    if (controls && flight.current && (flyBox || flight.current.home)) {
      // Where the part is now (it may be exploding), and far enough to see all of it; or home.
      const off = new THREE.Vector3();
      if (flyBox && !flight.current.box) for (const u of units) if (u.group === focus) off.copy(u.node.position).sub(u.rest).applyMatrix3(new THREE.Matrix3().setFromMatrix4(u.node.parent!.matrixWorld));
      const fov = THREE.MathUtils.degToRad(camera.fov) * Math.min(1, camera.aspect);
      const goalTarget = flyBox ? flyBox.getCenter(new THREE.Vector3()).add(off) : frame.target.clone().applyMatrix4(parent);
      const dist = flyBox ? Math.max(flyBox.getSize(new THREE.Vector3()).length() * 0.65, Math.min(0.05, homeDist.current * 0.01)) / Math.sin(fov / 2) : frame.dist;
      const goalPos = goalTarget.clone().addScaledVector(flight.current.dir, dist);
      const a = reduced ? 1 : 1 - Math.exp(-dt * 6);
      // Arc between directions to keep the camera out of the vehicle. Damping
      // the log of distance makes the long trip to Voyager's record feel even.
      const offset = camera.position.clone().sub(controls.target);
      const from = Math.max(1e-9, offset.length());
      const turn = new THREE.Quaternion().setFromUnitVectors(offset.normalize(), flight.current.dir);
      offset.applyQuaternion(new THREE.Quaternion().slerp(turn, a));
      controls.target.lerp(goalTarget, a);
      camera.position.copy(controls.target).addScaledVector(offset, from * (dist / from) ** a);
      controls.update();
      // Done once there and the part has stopped moving.
      if (t.current === goal && camera.position.distanceTo(goalPos) < dist * 0.002 && controls.target.distanceTo(goalTarget) < dist * 0.002) flight.current = null;
      else if (demand) invalidate();
    }
    // The pivot stays a little ahead of the camera, so zooming keeps going instead of slowing to
    // a stop at it (zoom heads for the cursor and takes the pivot along).
    if (controls && !flight.current) {
      const floor = Math.min(homeDist.current, frame.dist) * 0.03;
      if (camera.position.distanceTo(controls.target) < floor) {
        controls.target.copy(camera.position).add(camera.getWorldDirection(new THREE.Vector3()).multiplyScalar(floor));
        controls.update();
      }
    }
    // Close up, the near plane comes in with the camera so small parts aren't clipped.
    if (controls) {
      const near = Math.min(homeNear.current, camera.position.distanceTo(controls.target) / 100);
      if (Math.abs(near - camera.near) > near * 0.05) { camera.near = near; camera.updateProjectionMatrix(); }
    }
  });

  useEffect(() => {
    for (const p of parts) for (const m of p.meshes) {
      for (const mat of (Array.isArray(m.material) ? m.material : [m.material]) as THREE.MeshStandardMaterial[]) {
        // A hovered faded part shows a little more of itself, so it reads as clickable.
        if (focus && !whole && p.group !== focus && mat.userData.restOpacity !== undefined)
          mat.opacity = ghost && !seen.has(p.group) ? GHOSTED : p.group === hover ? HOVER_FADED : FADED;
        if (!mat.emissive) continue;
        if (!mat.userData.rest) mat.userData.rest = mat.emissive.clone();
        const lit = ((explore || canFocus(p.group)) && p.group === hover) || (!exhibit && hover === WHOLE && !canFocus(p.group));
        mat.emissive.copy(lit ? HIGHLIGHT : signal?.to === p.group && !focus ? ROUTED : mat.userData.rest);
      }
    }
    // Without explore, `hover` is a hinge group: light up the parts that move.
    if (!explore) for (const m of hinges.meshes(hover)) {
      for (const mat of (Array.isArray(m.material) ? m.material : [m.material]) as THREE.MeshStandardMaterial[]) {
        if (mat.emissive && mat.userData.rest) mat.emissive.copy(HIGHLIGHT);
      }
    }
  }, [hover, focus, parts, explore, hinges, signal]); // eslint-disable-line react-hooks/exhaustive-deps
  // The part under the pointer. While one is focused, the others are see-through, so a ray
  // that reaches the focused part picks it even through faded parts in front of it.
  const pick = (e: ThreeEvent<PointerEvent | MouseEvent>) => {
    // Only this model's own parts: with the inside shown, the ray also crosses the faded outside.
    const groups = e.intersections.filter((i) => within(i.object, scene)).map((i) => groupOf(i.object, scene));
    if (ghost) return groups.find((g) => seen.has(g)) ?? null;
    if (!explore) {
      // A listed part: the one in front, or, while one is focused (the rest see-through), any
      // listed part along the ray. Anywhere else on the model: the whole model.
      const listed = focus && !whole ? groups.find(canFocus) : groups[0] && canFocus(groups[0]) ? groups[0] : undefined;
      return listed ?? (groups.length ? WHOLE : null);
    }
    return focus && groups.includes(focus) ? focus : groups[0] ?? groupOf(e.object, scene);
  };
  // The play part, if it's the first of this model's parts under the pointer (even ghosted).
  const onPlayPart = (e: ThreeEvent<PointerEvent | MouseEvent>) => {
    const first = e.intersections.find((i) => within(i.object, scene));
    return !!playPart && !!first && groupOf(first.object, scene) === playPart;
  };
  const powerKnob = (o: THREE.Object3D) => receiver && !ghost && tagged(o)?.name.startsWith("power_knob");
  const onMove = (e: ThreeEvent<PointerEvent>) => {
    if (engine) return;
    if (powerKnob(e.object)) { e.stopPropagation(); setHover(null); gl.domElement.style.cursor = "pointer"; return; }
    if (inspect && installedPart(e.object, e.faceIndex)) { e.stopPropagation(); setHover(null); gl.domElement.style.cursor = "pointer"; return; }
    if (onPlayPart(e)) { e.stopPropagation(); setHover(null); gl.domElement.style.cursor = "pointer"; return; }
    // Seen through the faded outside, the inside file's parts behind it get the event.
    if (ghost) { const g = pick(e); setHover(g); if (g) { e.stopPropagation(); gl.domElement.style.cursor = "pointer"; } return; }
    e.stopPropagation();
    const h = hingeGroup(e.intersections[0]?.object ?? e.object, scene);
    const g = h ?? pick(e);
    setHover(explore ? pick(e) : g);
    gl.domElement.style.cursor = h || (!explore && g) ? "pointer" : "";
  };
  const onClick = (e: ThreeEvent<MouseEvent>) => {
    if (e.delta > 4) return; // the end of an orbit drag, not a click
    if (engine) return;
    const part = inspect && installedPart(e.object, e.faceIndex);
    if (part) { e.stopPropagation(); gl.domElement.style.cursor = ""; setHover(null); inspect?.(part); return; }
    if (onPlayPart(e)) { e.stopPropagation(); onPlay?.(); return; }
    if (ghost) { const g = pick(e); if (g) { e.stopPropagation(); setFocus(g === focus ? null : g); } return; }
    e.stopPropagation();
    // A part on a hinge with somewhere to go (its joint's move_to) moves instead of focusing.
    const h = hingeGroup(e.intersections[0]?.object ?? e.object, scene);
    if (powerKnob(e.object)) { receiver?.power(); return; }
    if (receiver && h === "channel_dial") { receiver.tune(); return; }
    if (mount && (h === "gcta_pan" || h === "gcta_tilt")) {
      mount.toggle(h === "gcta_pan" ? "pan" : "tilt");
      return;
    }
    if (h) { hinges.toggle(h); invalidate(); return; }
    const g = pick(e); // without explore: a listed part, or nothing
    if (!g) return;
    setFocus(g === focus ? null : g); // another part moves the focus to it
  };
  // The label is drawn by the Viewer in a fixed panel, so it never covers the part.
  const label = engine || stack ? null : explore ? hover ?? focus : (hover && canFocus(hover) ? hover : null) ?? focus;
  useEffect(() => {
    const box = label === WHOLE ? new THREE.Box3().setFromObject(scene) : label ? boxes.get(label) : undefined;
    const name = label === WHOLE ? title ?? "Whole model" : focusable.find((f) => f.part === label)?.label ?? label;
    onLabel(label && box ? { name: name!, size: box.getSize(new THREE.Vector3()) } : null);
  }, [label, boxes, onLabel, focusable]); // eslint-disable-line react-hooks/exhaustive-deps
  return <>
    {stack && <group ref={companion}>
      <Suspense fallback={null}><OtherStage ship={probe === "superheavy"} /></Suspense>
    </group>}
    <primitive object={scene} onPointerMove={stack ? undefined : onMove} onClick={stack ? undefined : onClick}
      onPointerOut={() => { setHover(null); gl.domElement.style.cursor = ""; }} />
    {inner && probe === "kv1310" && <Suspense fallback={null}>
      <Sweep scene={scene} start={playStart} />
    </Suspense>}
    {receiver?.powered && !ghost && <Suspense fallback={null}>
      <Trinitron scene={scene} channel={receiver.channel} reduced={reduced} />
    </Suspense>}
    {inner && probe === "gg1320" && !hide.includes("laser_path") && !focus && <RingBeams scene={scene} reduced={reduced} />}
    {signal && <Suspense fallback={null}>
      <SignalPath signal={signal} boxes={boxes} offsets={exploded ? offsets : undefined} scene={scene} reduced={reduced} hidden={!!focus} />
    </Suspense>}
    {probe === "flyer" && <Propellers scene={scene} running={spinning} />}
    {probe === "b29" && <>
      <BayDoors scene={scene} open={bayView(shot)} reduced={reduced} />
      {night && <NightLighting scene={scene} />}
      <pointLight position={[9.8, 3.71, -0.12]} color={night ? "#ef6936" : "#ffeed9"} intensity={night ? 9 : 1.05} distance={2.8} />
    </>}
    {probe === "sls" && shot === "RS-25s" && !exploded && !focus && <SLSBells source={gltf.scene} stage={scene} />}
    {engine && <Suspense fallback={null}><InstalledEngine engine={engine} stage={scene} /></Suspense>}
  </>;
}

// Only the combined view requests the second GLB. Both stages stay in
// the existing canvas and retain the same camera and orbit controls.
function OtherStage({ ship }: { ship: boolean }) {
  const { scene } = useGLTF(ship ? "/models/starship.glb" : "/models/superheavy.glb", "/draco/");
  const other = useMemo(() => packStage(scene), [scene]);
  useEffect(() => () => {
    for (const mesh of other.children) if (mesh instanceof THREE.Mesh) mesh.geometry.dispose();
  }, [other]);
  return <primitive object={other} />;
}

export type Focusable = { part: string; label: string };
// The focus for the whole model (a model without explore, clicked off its listed parts).
const WHOLE = "\u0000whole";
const NONE: Focusable[] = [];
const NO_PARTS: string[] = [];
export type Play = { part?: string; button?: string; note?: string; light?: [number, number] };

// Hinged parts: joints the build exported with a "joint_move_to" (the spec's joints). A click
// on a part under one turns every joint in its group to that angle, or back to rest. The axis
// is stored in Blender's frame (z up); the glTF is y up, so (x, y, z) -> (x, z, -y).
type Hinge = { node: THREE.Object3D; axis: THREE.Vector3; rest: THREE.Quaternion; restDeg: number; to: number; group: string; now: number };

function hingeGroup(o: THREE.Object3D | null, scene: THREE.Object3D): string | null {
  for (let n = o; n && n !== scene; n = n.parent) {
    if (typeof n.userData.joint_move_to === "number") return (n.userData.joint_group as string | undefined) ?? n.name;
  }
  return null;
}

function useHinges(scene: THREE.Object3D, instant: boolean, demand: boolean) {
  const invalidate = useThree(s => s.invalidate);
  const hinges = useMemo(() => {
    const hs: Hinge[] = [];
    scene.traverse((o) => {
      const u = o.userData;
      if (!Array.isArray(u.joint_axis) || typeof u.joint_move_to !== "number") return;
      const restDeg = typeof u.angle_deg === "number" ? u.angle_deg : 0;
      hs.push({ node: o, axis: new THREE.Vector3(u.joint_axis[0], u.joint_axis[2], -u.joint_axis[1]).normalize(),
        rest: o.quaternion.clone(), restDeg, to: u.joint_move_to, group: u.joint_group ?? o.name, now: restDeg });
    });
    return hs;
  }, [scene]);
  const moved = useRef(new Set<string>());
  useEffect(() => { moved.current = new Set(); }, [scene]);
  const q = useMemo(() => new THREE.Quaternion(), []);
  useFrame((_, dt) => {
    const a = instant ? 1 : Math.min(demand ? 0.5 : 1, dt * 6);
    for (const h of hinges) {
      const goal = moved.current.has(h.group) ? h.to : h.restDeg;
      if (Math.abs(goal - h.now) < 1e-3) { if (h.now === goal) continue; h.now = goal; } else h.now += (goal - h.now) * a;
      if (demand && h.now !== goal) invalidate();
      // About the axis in the parent's frame, from the exported pose.
      h.node.quaternion.copy(q.setFromAxisAngle(h.axis, THREE.MathUtils.degToRad(h.now - h.restDeg)).multiply(h.rest));
    }
  });
  const byGroup = useMemo(() => {
    const m = new Map<string, THREE.Mesh[]>();
    for (const h of hinges) h.node.traverse((o) => {
      if ((o as THREE.Mesh).isMesh) m.set(h.group, [...(m.get(h.group) ?? []), o as THREE.Mesh]);
    });
    return m;
  }, [hinges]);
  return useMemo(() => ({
    meshes: (group: string | null) => (group ? byGroup.get(group) ?? [] : []),
    set: (group: string, active: boolean) => {
      if (active) moved.current.add(group); else moved.current.delete(group);
    },
    toggle: (group: string) => {
      const s = moved.current;
      if (s.has(group)) s.delete(group); else s.add(group);
    },
  }), [byGroup]);
}


function PartLabel({ name, size, row, hasBreakdown, stale }: {
  name: string; size: THREE.Vector3; row?: Breakdown["families"][string]; hasBreakdown: boolean; stale: boolean;
}) {
  const off = row?.centre_offset ? Math.hypot(...row.centre_offset) : null;
  return (
    <div className={styles.partLabel}>
      <div>{name}</div>
      <div className={styles.dim}>{blenderSize(size).map(m2).join(" × ")}</div>
      {hasBreakdown && (
        row?.ref && off !== null
          ? <div className={off > 0.15 ? styles.bad : styles.ok}>NASA: {m2(off)} off · {row.ref.pieces} pieces</div>
          : <div className={styles.bad}>not matched in NASA&apos;s model</div>
      )}
      {hasBreakdown && stale && <div className={styles.dim}>breakdown is from an older build</div>}
    </div>
  );
}

class ViewerBoundary extends Component<{ children: ReactNode; resetKey: string }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidUpdate(prev: { resetKey: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.failed) this.setState({ failed: false });
  }
  render() { return this.state.failed ? <div className={styles.empty}>Could not load the model.</div> : this.props.children; }
}

// `compact`: embedded in a scrolling page (the terminal): no wheel zoom, so the wheel scrolls the page.
// `focus`/`onFocus`: the focused part, when the page around the viewer also picks it (the /circuit block list).
// `internalUrl`: the model's inside parts (internal.glb), loaded when "Internal" is pressed.
// `light`: inside groups that draw the light's path, shown only while "Light" is on.
// `play`: clicking its part (play.part), or its button (play.button, which also opens the inside), plays the
// model's animation; the light shows during play.light [t0, t1], and play.note beside the buttons until it ends.
// `held`: the model is held in the hand (a board that drives a model): dragging turns it about its
// centre instead of orbiting, shift-drag about its long side (x), double-click sets it straight.
export function Viewer({ children, panel, probe, initialShot, initialInside = false, title, url, breakdown, stale, compact, onReady, focus: shown, onFocus, explore = true, focusable = NONE, explodable = NO_PARTS, internalUrl, insideFlip, light = NO_PARTS, play = null, held }: {
  children?: ReactNode; panel?: HTMLDivElement | null; probe: string; initialInside?: boolean; initialShot?: string; title?: string; url: string; breakdown: Breakdown | null; stale: boolean; compact?: boolean; onReady?: () => void;
  focus?: string | null; onFocus?: (f: string | null) => void; explore?: boolean; focusable?: Focusable[]; explodable?: string[];
  internalUrl?: string; insideFlip?: string | null; light?: string[]; play?: Play | null; held?: React.RefObject<Held>;
}) {
  const [selected, setSelected] = useState<string>();
  const [section, setSection] = useState<string>();
  const [shot, setShot] = useState(initialShot);
  const [spinning, setSpinning] = useState(false);
  const [night, setNight] = useState(false);
  const cabin = probe === "b29" && ["Cockpit", "Flight deck", "Instruments", "Crew stations"].includes(shot ?? "");
  const [aim, setAim] = useState({ pan: false, tilt: false });
  const mount: TVMount | undefined = probe === "lrv" ? {
    ...aim, toggle(axis) { setAim(p => ({ ...p, [axis]: !p[axis] })); },
  } : undefined;
  const [detached, setDetached] = useState(false);
  const huygens = probe === "cassini" && shot === "Huygens";
  const opening = presentation(probe);
  const stack = isStage(probe) && shot === "Full stack";
  const staged = stack || probe === "eagle" || probe === "saturn-v" || probe === "sls";
  const [exploded, setExploded] = useState(false);
  const [inside, setInside] = useState(initialInside);
  const [signal, setSignal] = useState<Signal>();
  const bus = probe === "voyager" && inside && !!internalUrl;
  const [powered, setPowered] = useState(false);
  const [channel, setChannel] = useState<Channel>(6);
  const receiver: Receiver | undefined = probe === "kv1310" ? {
    powered, channel,
    power() { setPowered(on => !on); },
    tune() { setChannel(ch => ch === 6 ? 9 : 6); setPowered(true); },
  } : undefined;
  const [innerFocus, setInnerFocus] = useState<string | null>(null);
  const [lit, setLit] = useState(false);
  const [playStart, setPlayStart] = useState<number | null>(null);
  const [flash, setFlash] = useState(false);
  const [noting, setNoting] = useState(false);
  const [queued, setQueued] = useState(false);
  const [loaded, setLoaded] = useState<string>();
  const start = () => { setPlayStart(performance.now()); setNoting(true); };
  // A short sweep would finish during the first download. Start its clock
  // only once the interior is actually mounted, with both files in sync.
  useEffect(() => {
    if (!queued || loaded !== internalUrl) return;
    const id = requestAnimationFrame(() => { setQueued(false); start(); });
    return () => cancelAnimationFrame(id);
  }, [queued, loaded, internalUrl]);
  useEffect(() => {
    setShot(initialShot);
    setSpinning(false);
    setNight(false);
    setAim({ pan: false, tilt: false });
    setDetached(false);
    setQueued(false);
    setLoaded(undefined);
    setSection(undefined);
    setSelected(undefined);
    setExploded(false);
    setInside(initialInside);
    setPowered(false);
    setChannel(6);
    setInnerFocus(null);
    setLit(false);
    setPlayStart(null);
    setNoting(false);
  }, [probe, initialShot, initialInside]);
  // The light shows while the shutter is open, whether or not "Light" is on.
  // Checked every frame against the animation's clock (timers drift when frames are slow).
  const [w0, w1] = play?.light ?? [-1, -1];
  useEffect(() => {
    setFlash(false);
    if (playStart === null || w0 < 0) return;
    let id = 0;
    const tick = () => {
      const e = (performance.now() - playStart) / 1000;
      setFlash(e >= w0 && e <= w1);
      if (e <= w1) id = requestAnimationFrame(tick);
    };
    tick();
    return () => cancelAnimationFrame(id);
  }, [playStart, w0, w1]);
  const [own, setOwn] = useState<string | null>(null);
  const focus = shown !== undefined ? shown : own;
  const setFocus = onFocus ?? setOwn;
  // Another model starts from its overview; a rebuild of the same one keeps the focus.
  useEffect(() => setFocus(null), [probe]); // eslint-disable-line react-hooks/exhaustive-deps
  // A held board is set straight when a block is focused: the flight to it aims at the block as loaded.
  useEffect(() => { if (held && focus) straighten(held.current); }, [focus, held]);
  const [label, setLabel] = useState<{ name: string; size: THREE.Vector3 } | null>(null);
  const [innerLabel, setInnerLabel] = useState<{ name: string; size: THREE.Vector3 } | null>(null);
  const shownLabel = inside ? innerLabel ?? (bus ? null : label) : label;
  const bay = shot === "Engine bay" && isStage(probe);
  const inspect = (name?: string) => { setFocus(null); setSelected(name); };
  const down = useRef<{ x: number; y: number } | null>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { setSelected(undefined); setFocus(null); setInnerFocus(null); } };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <ViewerBoundary resetKey={url}>
      {panel && probe === "voyager" && (bus || shot === "RTGs" || shot === "Generator") && createPortal(
        <Suspense fallback={null}>
          <VoyagerPanel inside={bus} ready={loaded === internalUrl} send={setSignal} focus={innerFocus} inspect={setInnerFocus} />
        </Suspense>, panel)}
      <div className={styles.tools} data-probe={probe} data-receiver={receiver ? "" : undefined} data-stage={isStage(probe) || isExhibit(probe) ? "" : undefined}>
        {selected && (
          <>
            <button className={styles.explode} onClick={() => inspect()}>← Engine bay</button>
            <a className={styles.explode} href={`/models?probe=${selected.includes("_vac_") ? "raptor3vac" : "raptor3"}`}>
              {selected.includes("_vac_") ? "Raptor Vacuum" : "Raptor 3"} ↗
            </a>
          </>
        )}
        {receiver && !inside && <>
          <button className={styles.explode} aria-pressed={powered} onClick={receiver.power}>
            {powered ? "Power off" : "Power on"}
          </button>
          <button className={styles.explode} onClick={receiver.tune}
            title={channel === 6 ? "Channel 9 · NASA first step" : "Channel 6 · Test card"}>
            {channel === 6 ? "Apollo 11" : "Test card"}
          </button>
        </>}
        {!selected && !inside && opening.views?.map(({ label }) => (
          <button key={label} aria-pressed={shot === label} className={styles.explode}
            onClick={() => { setFocus(null); setExploded(false); setDetached(false); setShot(shot === label ? undefined : label); }}>
            {shot === label ? "Overview" : label}
          </button>
        ))}
        {mount && shot === "TV camera" && <>
          <button className={styles.explode} aria-pressed={mount.pan} onClick={() => mount.toggle("pan")}>Pan</button>
          <button className={styles.explode} aria-pressed={mount.tilt} onClick={() => mount.toggle("tilt")}>Tilt</button>
        </>}
        {cabin && (
          <button className={styles.explode} aria-pressed={night} onClick={() => setNight(n => !n)}>
            {night ? "Day lighting" : "Night lighting"}
          </button>
        )}
        {probe === "b29" && bayView(shot) && (
          <span className={styles.bayNote}>Little Boy · museum replica</span>
        )}
        {probe === "flyer" && (
          <button className={styles.explode} aria-pressed={spinning} onClick={() => setSpinning(s => !s)}>
            {spinning ? "Stop propellers" : "Spin propellers"}
          </button>
        )}
        {inside && opening.sections?.map(({ label }) => (
          <button key={label} className={styles.explode} aria-pressed={section === label}
            onClick={() => { setInnerFocus(null); setSection(section === label ? undefined : label); }}>
            {section === label ? label === "Explode" ? "Assemble" : "Overview" : label}
          </button>
        ))}
        {bay && !selected && <>
          <button className={styles.explode} onClick={() => inspect(probe === "starship" ? "ship_engine_sl_0" : "booster_engine_00")}>Raptor 3</button>
          {probe === "starship" && <button className={styles.explode} onClick={() => inspect("ship_engine_vac_0")}>Vacuum</button>}
        </>}
        {huygens && <>
          <button className={styles.explode} aria-pressed={detached} onClick={() => { setFocus(null); setDetached(!detached); }}>
            {detached ? "Dock" : "Release"}
          </button>
          <a className={styles.explode} href="/models?probe=huygens">Entry probe ↗</a>
        </>}
        {probe === "x15" && exploded && <a className={styles.explode} href="/models?probe=xlr99">XLR99 ↗</a>}
        {/* Without explore, only the spec's listed parts move; its focusable parts are clicked on the model. */}
        {/* Voyager can also separate its booms with the covers on. */}
        {!huygens && (!internalUrl || (probe === "voyager" && !inside)) && (stack || explore || explodable.length > 0) && (
          <button className={`${styles.explode} ${exploded ? styles.active : ""}`} aria-pressed={exploded}
            onClick={() => {
              const span = opening.views?.some(v => v.label === "Full span");
              if (!stack && (span || opening.separated)) {
                setFocus(null);
                setShot(!exploded && span ? "Full span" : undefined);
              }
              setExploded(!exploded);
            }}>
            {staged ? (exploded ? "Join stages" : "Separate stages") : (exploded ? "Assemble" : "Explode")}
          </button>
        )}
        {internalUrl && (
          <button className={`${styles.explode} ${inside ? styles.active : ""}`}
            onClick={() => {
              setFocus(null);
              setInnerFocus(null);
              setExploded(false);
              setSection(undefined);
              setLoaded(undefined);
              setQueued(false);
              setPlayStart(null);
              setNoting(false);
              setLabel(null);
              setInnerLabel(null);
              setSignal(undefined);
              setInside(!inside);
            }}>
            {inside ? "Exterior" : "Internal"}
          </button>
        )}
        {/* "play": {"button": label}: a button that plays the animation (opening the inside, if any). */}
        {play?.button && (
          <button className={styles.explode}
            disabled={queued}
            onClick={() => {
              if (!internalUrl) { start(); return; }
              setFocus(null); setInnerFocus(null); setExploded(false); setInside(true);
              if (probe === "kv1310") setSection("Tube");
              setPlayStart(null); setQueued(true);
            }}>
            {play.button}
          </button>
        )}
        {noting && play?.note && <span className={styles.playNote}>{play.note}</span>}
        {inside && light.length > 0 && (
          <button className={`${styles.explode} ${lit ? styles.active : ""}`} onClick={() => { setInnerFocus(null); setLit((x) => !x); }}>
            {probe === "gg1320" ? "Beams" : probe === "hubble" ? "Light path" : "Light"}
          </button>
        )}
      </div>
      {bus && loaded !== internalUrl && <span className={styles.explain}>Loading equipment bays…</span>}
      {inside && lit && probe === "gg1320" && (
        <span className={styles.explain}>Two beams travel in opposite directions. Orange shows the discharge.</span>
      )}
      {inside && lit && probe === "hubble" && (
        <span className={styles.explain}>
          Incoming light → primary → secondary → focus
          <a href="https://science.nasa.gov/photojournal/hubble-captures-view-of-mystic-mountain/" target="_blank" rel="noopener noreferrer">
            WFC3 · Mystic Mountain ↗
          </a>
        </span>
      )}
      {shownLabel && (
        <PartLabel name={shownLabel.name} size={shownLabel.size} row={breakdown?.families[shownLabel.name]}
          hasBreakdown={!!breakdown} stale={stale} />
      )}
      <Canvas frameloop={(isStage(probe) && !explore) || (isExhibit(probe) && url.startsWith("/models/")) ? "demand" : "always"} camera={{ fov: 35, position: [6, 4, 8] }} dpr={[1, 2]}
        onPointerDown={(e) => { down.current = { x: e.clientX, y: e.clientY }; }}
        onPointerMissed={(e) => {
          // A click on empty space unfocuses; the end of an orbit drag doesn't.
          const d = down.current;
          if (d && Math.hypot(e.clientX - d.x, e.clientY - d.y) <= 4) { setFocus(null); setInnerFocus(null); }
        }}>
        <color attach="background" args={["#090909"]} />
        <StudioLights rim={opening.rim} steel={isStage(probe) || probe === "rs25"} />
        <FlipGroup key={url} flipped={inside && insideFlip === "x"}>
          <Suspense fallback={null}>
            {!bus && <HeldGroup held={held}>
              <Model probe={probe} mount={mount} spinning={spinning} night={cabin && night} receiver={receiver} shot={shot} released={huygens && detached} inspect={bay ? inspect : undefined} selected={selected} key={url} url={url} title={title} exploded={exploded} focus={inside ? innerFocus : focus} setFocus={inside ? setInnerFocus : setFocus} onLabel={setLabel}
                onReady={onReady} explore={explore} focusable={focusable} explodable={explodable} ghost={inside} playStart={playStart}
                playPart={play?.part ?? null} onPlay={start} onEnd={internalUrl ? undefined : () => setNoting(false)} />
              {!exploded && children}
            </HeldGroup>}
          </Suspense>
          <Suspense fallback={null}>
            {inside && internalUrl && (
              <Model probe={probe} signal={bus ? signal : undefined} shot={section} onReady={() => setLoaded(internalUrl)} key={internalUrl} url={internalUrl} exploded={bus && section === "Explode"} focus={innerFocus} setFocus={setInnerFocus} onLabel={setInnerLabel} inner hide={lit || flash ? NO_PARTS : light} playStart={playStart} onEnd={() => setNoting(false)} />
            )}
          </Suspense>
        </FlipGroup>
        <OrbitControls makeDefault enableZoom={!compact} enableRotate={!held} zoomToCursor />
      </Canvas>
    </ViewerBoundary>
  );
}

// Turns the model (outside and inside files together) half a turn about x, about its centre,
// while `flipped`: the inside view of a model whose interesting side faces down, without moving
// the camera.
function FlipGroup({ flipped, children }: { flipped: boolean; children: React.ReactNode }) {
  const g = useRef<THREE.Group>(null);
  const pivot = useRef<THREE.Vector3 | null>(null);
  const t = useRef(0);
  useFrame((_, dt) => {
    const grp = g.current;
    if (!grp) return;
    const goal = flipped ? 1 : 0;
    if (t.current === goal) return;
    // The centre as loaded (still unturned when the first flip starts).
    if (!pivot.current) pivot.current = new THREE.Box3().setFromObject(grp).getCenter(new THREE.Vector3());
    t.current += Math.sign(goal - t.current) * Math.min(Math.abs(goal - t.current), dt / 1.2);
    const q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI * smooth(t.current));
    grp.quaternion.copy(q);
    grp.position.copy(pivot.current).sub(pivot.current.clone().applyQuaternion(q));
  });
  return <group ref={g}>{children}</group>;
}

// The held model's turn, about the centre it had when loaded, and the drags that change it.
function HeldGroup({ held, children }: { held?: React.RefObject<Held>; children: React.ReactNode }) {
  const g = useRef<THREE.Group>(null);
  const centre = useRef<THREE.Vector3 | null>(null);
  const camera = useThree((s) => s.camera);
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    if (!held) return;
    const el = gl.domElement;
    let last: { x: number; y: number } | null = null;
    const down = (e: PointerEvent) => { last = { x: e.clientX, y: e.clientY }; };
    const move = (e: PointerEvent) => {
      if (!last) return;
      const dx = e.clientX - last.x, dy = e.clientY - last.y;
      last = { x: e.clientX, y: e.clientY };
      const k = 0.008; // radians per pixel
      const h = held.current;
      if (e.shiftKey) {
        // About the board's own long side.
        h.q.premultiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0).applyQuaternion(h.q), dx * k));
      } else {
        // About the screen's up and right: the face toward you follows the drag.
        const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
        const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
        h.q.premultiply(new THREE.Quaternion().setFromAxisAngle(up, dx * k))
          .premultiply(new THREE.Quaternion().setFromAxisAngle(right, dy * k));
      }
      h.q.normalize();
    };
    const up = () => { last = null; };
    const straight = () => straighten(held.current);
    el.addEventListener("pointerdown", down);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    el.addEventListener("dblclick", straight);
    el.style.cursor = "grab";
    return () => {
      el.removeEventListener("pointerdown", down);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      el.removeEventListener("dblclick", straight);
      el.style.cursor = "";
    };
  }, [held, gl, camera]);
  useFrame(() => {
    const grp = g.current;
    if (!grp || !held) return;
    if (!centre.current) {
      const box = new THREE.Box3().setFromObject(grp);
      if (box.isEmpty()) return;
      centre.current = box.getCenter(new THREE.Vector3());
    }
    // Turn about the centre: move it to the origin, turn, move it back.
    const c = centre.current;
    grp.quaternion.copy(held.current.q);
    grp.position.copy(c).sub(c.clone().applyQuaternion(held.current.q));
  });
  return <group ref={g}>{children}</group>;
}

function straighten(h: Held) { h.q.identity(); h.snap++; }

function fmt(v: number | null, unit: string) {
  if (v === null) return "—";
  if (unit === "bytes") return `${(v / 1e6).toFixed(2)} MB`;
  if (unit === "tris") return v.toLocaleString();
  return `${v} ${unit}`;
}

// The live site's copy of this probe: current, behind (its own files changed since approve), or
// possibly behind (shared harness code changed: a rebuild shows whether the model differs).
function Published({ p }: { p: Probe["published"] }) {
  if (!p) return <span className={styles.dim}>not published</span>;
  if (p.own.length) return <span className={styles.bad} title={p.own.join("\n")}>live version behind ({p.own.length} files)</span>;
  if (p.shared.length) return <span className={styles.stepNow} title={p.shared.join("\n")}>shared code changed since approve</span>;
  return <span className={styles.ok}>live version current</span>;
}

// A circuit board's blocks (out/<board>/<board>.json): click one to focus it on the board.
function BoardBlocks({ url, focus, setFocus }: { url: string; focus: string | null; setFocus: (f: string | null) => void }) {
  const [data, setData] = useState<{ blocks: { name: string; parts: { ref: string; value: string; package: string }[] }[] } | null>(null);
  useEffect(() => {
    let alive = true;
    fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).then((d) => { if (alive) setData(d); }).catch(() => {});
    return () => { alive = false; };
  }, [url]);
  const block = data?.blocks.find((x) => x.name === focus);
  return (
    <div className={styles.boardBlocks}>
      {data?.blocks.map((x) => (
        <button key={x.name} onClick={() => setFocus(x.name === focus ? null : x.name)} className={x.name === focus ? styles.active : ""}>
          {x.name} <span className={styles.dim}>{x.parts.length}</span>
        </button>
      ))}
      {block && <div className={styles.dim}>{block.parts.map((p) => `${p.ref} ${p.value}`).join(" · ")}</div>}
    </div>
  );
}

export default function ModelsDashboard() {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  // Which worktree's build to show, per probe, when the user picked one (else the newest).
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [view, setView] = useState<"build" | "reference" | "close-ups">("build");
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const fromUrl = new URLSearchParams(window.location.search).get("probe");
    if (fromUrl) setSelected(fromUrl);
    else try { setSelected(localStorage.getItem(SELECTED_KEY)); } catch { /* storage unavailable */ }
    let alive = true;
    const poll = async () => {
      try {
        const res = await fetch("/api/models/status", { cache: "no-store" });
        if (!res.ok) throw new Error();
        const next: Status = await res.json();
        if (alive) { setStatus(next); setError(false); }
      } catch { if (alive) setError(true); }
      if (alive) setNow(Date.now());
    };
    poll();
    const id = setInterval(poll, 1000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  // Follow a probe when a build of it starts, so the page shows whatever is happening
  // now; the build that was already finished when the page loaded doesn't count.
  const currentProbe = status?.current?.probe;
  const currentTree = status?.current?.worktree;
  const currentAt = status?.current?.at;
  const seenAt = useRef<number | null | undefined>(undefined);
  useEffect(() => {
    if (currentAt === undefined) return;
    if (seenAt.current === undefined) { seenAt.current = currentAt; return; }
    if (currentAt !== seenAt.current && currentProbe) {
      setSelected(currentProbe);
      if (currentTree) setPicked((p) => ({ ...p, [currentProbe]: currentTree }));
    }
    seenAt.current = currentAt;
  }, [currentProbe, currentTree, currentAt]);

  const choose = (name: string) => {
    setSelected(name);
    setView("build");
    try { localStorage.setItem(SELECTED_KEY, name); } catch { /* storage unavailable */ }
  };

  const probe = status?.probes.find((p) => p.name === selected) ?? status?.probes[0];
  const src = probe?.worktrees.find((w) => w.worktree === picked[probe.name]) ?? probe?.worktrees[0];
  const wt = src?.worktree ?? "";
  const cur = status?.current?.probe === probe?.name && status?.current?.worktree === wt ? status?.current : null;
  const b = src?.build;
  const hasRef = !!src?.refs.includes("reference-sheet.png");
  // Until a probe has its own build, its reference sheet is all there is to show.
  const views = [b?.sheet && "build", hasRef && "reference", b?.closeups?.length && "close-ups"]
    .filter(Boolean) as ("build" | "reference" | "close-ups")[];
  const shown = views.includes(view) ? view : views[0];
  const sheetUrl = !probe ? null
    : shown === "reference" ? file(wt, `refs/${probe.name}/reference-sheet.png`)
    : shown === "close-ups" ? file(wt, `out/${probe.name}/closeups.png`, b?.started)
    : b?.sheet ? file(wt, `out/${probe.name}/sheet.png`, b.started) : null;
  const board = probe?.kind === "circuit";
  const [packed, setPacked] = useState(true);
  const preview = packed && b?.preview && !board ? b.preview : null;
  const glbUrl = probe && b?.glb ? file(wt, board ? `circuit/${probe.name}/${b.glb}` :
    `out/${probe.name}/${preview ? "preview/" : ""}${probe.name}.glb`, preview?.at ?? b.started) : null;
  const internalUrl = probe && !board && b?.glb_internal ? file(wt, `out/${probe.name}/${preview ? `preview/internal/${probe.name}.glb` : "internal.glb"}`, preview?.at ?? b.started) : undefined;
  const [focus, setFocus] = useState<string | null>(null); // a board's block, picked in its list or on the board
  useEffect(() => setFocus(null), [probe?.name]);

  // The reference breakdown, if `run.py explode` has been run for this probe; re-read every
  // few seconds since it is written outside the build. Needs a measured reference model.
  const [breakdown, setBreakdown] = useState<Breakdown | null>(null);
  const probeName = probe?.name;
  useEffect(() => {
    if (!probeName || !hasRef || !wt) return;
    let alive = true;
    const load = async () => {
      try {
        const res = await fetch(file(wt, `out/${probeName}/ref/explode.json`), { cache: "no-store" });
        const next = res.ok ? await res.json() : null;
        if (alive) setBreakdown(next);
      } catch { if (alive) setBreakdown(null); }
    };
    load();
    const id = setInterval(load, 5000);
    return () => { alive = false; clearInterval(id); setBreakdown(null); };
  }, [probeName, hasRef, wt]);
  const stale = !!breakdown && !!b && breakdown.build_started !== b.started;
  const state = !status ? (error ? "offline" : "") : cur?.state === "running" ? "building"
    : b?.error ? "error" : b ? (b.ok ? "pass" : "fail") : "not built";
  const dot = cur?.state === "running" ? styles.running : b?.ok ? styles.ok : b ? styles.bad : "";

  const live = cur ?? null; // telemetry follows the tab and the worktree shown
  const running = live?.state === "running";
  const anyRunning = status?.current?.state === "running";
  const passed = b?.checks?.filter((c) => c.ok).length ?? 0;

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <nav className={styles.tabs}>
          {status?.probes.map((p) => {
            const pb = p.worktrees[0]?.build;
            const busy = anyRunning && status.current?.probe === p.name;
            return (
              <button key={p.name} onClick={() => choose(p.name)} className={p.name === probe?.name ? styles.active : ""}>
                <span className={`${styles.dot} ${busy ? styles.running : !pb ? "" : pb.ok ? styles.ok : styles.bad}`} />
                {p.name}
              </button>
            );
          })}
        </nav>
        <div className={styles.telemetry}>
          {live && running ? (
            <span className={styles.stepNow}>building {Math.max(1, STEPS.indexOf(live.step) + 1)}/{STEPS.length}</span>
          ) : live?.step === "error" ? (
            <span className={styles.bad}>build error</span>
          ) : null}
          {b ? (
            <>
              {b.checks && <span className={passed === b.checks.length ? styles.ok : styles.bad}>{passed}/{b.checks.length} checks</span>}
              <span className={styles.dim}>
                {b.seconds !== undefined ? `${b.seconds}s build · ` : ""}{ago(b.started, now)}{live ? ` · ${live.session}` : ""}
              </span>
            </>
          ) : probe ? <span className={styles.dim}>not built yet{hasRef ? " · showing reference" : ""}</span> : null}
          {probe && src && (probe.worktrees.length > 1 ? (
            <span className={styles.trees} title="worktree this build is from">
              {probe.worktrees.map((w) => (
                <button key={w.worktree} onClick={() => setPicked((p) => ({ ...p, [probe.name]: w.worktree }))}
                  className={w.worktree === wt ? styles.active : ""} title={w.branch ? `branch ${w.branch}` : undefined}>
                  {w.label}{w.working ? " (changing)" : ""}{w.worktree === wt ? "" : w.build ? ` · ${ago(w.build.started, now)}` : " · not built"}
                </button>
              ))}
            </span>
          ) : <span className={styles.dim} title={src.branch ? `branch ${src.branch}` : undefined}>from {src.label}{src.working ? " (changing)" : ""}</span>)}
          {b?.preview && !board && (
            <span className={styles.trees}>
              <button aria-pressed={!packed} className={!packed ? styles.active : ""} onClick={() => setPacked(false)}>Raw</button>
              <button aria-pressed={packed} className={packed ? styles.active : ""} onClick={() => setPacked(true)}>Web · {Math.round(b.preview.bytes / 1000)} KB</button>
            </span>
          )}
          {probe && !probe.fixture && !board && <Published p={probe.published} />}
          {anyRunning && !running && (
            <span className={styles.dim}>building {status?.current?.probe} in {status?.current?.label}</span>
          )}
          {error && <span className={styles.bad}>offline</span>}
        </div>
      </header>
      <div className={styles.grid}>
        <div className={styles.viewCell}>
          {glbUrl ? <Viewer probe={probe!.name} url={glbUrl} breakdown={breakdown} stale={stale} internalUrl={internalUrl} insideFlip={probe!.insideFlip} light={probe!.light} play={probe!.play}
            {...(board ? { focus, onFocus: setFocus } : {})} /> : <div className={styles.empty}>{probe ? "no export" : ""}</div>}
        </div>
        <div className={styles.side}>
          <div className={styles.sheetCell}>
            {board && b?.glb ? <BoardBlocks url={file(wt, `circuit/${probe!.name}/${probe!.name}.json`, b.started)} focus={focus} setFocus={setFocus} />
              : sheetUrl ? <img className={styles.sheet} src={sheetUrl} alt="" /> : <div className={styles.empty}>no sheet</div>}
            {views.length > 1 && (
              <div className={styles.toggle}>
                {views.map((v) => (
                  <button key={v} onClick={() => setView(v)} className={v === shown ? styles.active : ""}>{v}</button>
                ))}
              </div>
            )}
          </div>
          <div className={styles.statusCell}>
            <div className={styles.statusLine}>
              <span className={`${styles.dot} ${dot}`} />
              <span>{probe?.name ?? "—"}</span>
              <span className={styles.dim}>{state}{b && cur?.state !== "running" ? ` · ${ago(b.started, now)}` : ""}</span>
            </div>
            {b?.error && <pre className={styles.error}>{b.error.trim().split("\n").slice(-3).join("\n")}</pre>}
            {b?.checks && (
              <table className={styles.checks}>
                <tbody>
                  {b.checks.map((c) => (
                    <tr key={c.name} className={c.ok ? "" : styles.bad}>
                      <td>{c.ok ? "✓" : "✗"}</td><td>{c.name}</td><td>{fmt(c.measured, c.unit)}</td><td className={styles.dim}>{fmt(c.expected, c.unit)}</td>
                    </tr>
                  ))}
                  {!board && b.baseline === null && <tr className={styles.stepNow}><td>?</td><td>baseline</td><td colSpan={2}>unreviewed</td></tr>}
                  {b.details && !b.details.reviewed && <tr className={styles.stepNow}><td>?</td><td>close-ups</td><td colSpan={2}>unreviewed</td></tr>}
                  {!!b.details?.changed.length && <tr className={styles.bad}><td>✗</td><td>close-ups</td><td colSpan={2}>{b.details.changed.join(", ")}</td></tr>}
                  {b.baseline?.changed && <tr className={styles.bad}><td>✗</td><td>baseline</td><td colSpan={2}>changed</td></tr>}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}
