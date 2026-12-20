"use client";

import { Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { Grid, Html, OrbitControls, useGLTF } from "@react-three/drei";
import * as THREE from "three";
import StudioLights from "../../models/StudioLights";
import styles from "./FinRocket.module.css";
import { command, type Gains, type Rocket } from "./sim";

// A board that drives the fin rocket (its recipe's "drives": "finrocket"): the board is on the bench,
// wired to the rocket's four servos. The rocket stays on its stand; the board's IMU reads the board's
// own attitude and turn rate, and the fins turn as the flight computer would command them.

export type FinRocketData = { rocket: Rocket; gains: Gains; rho: number };

// The board's turn in the viewer (three.js frame, from where it lay when loaded), changed by dragging.
// `snap` counts the times it was set straight at once, which the gyro must not read as a turn.
export type Held = { q: THREE.Quaternion; snap: number };

// The board lies with its long side along x; in the rocket that side runs along the rocket's axis
// (y up in three.js). M turns y onto x, so the board as loaded counts as the rocket standing upright
// and a turn about the board's long side is a roll. The controller is z up: (x, y, z) -> (x, z, -y).
const M = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), -Math.PI / 2);
const Mi = M.clone().invert();
const C = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -Math.PI / 2);
const Ci = C.clone().invert();
const attitude = (h: Held) => Ci.clone().multiply(Mi).multiply(h.q).multiply(M).multiply(C);

type Bench = { prev: THREE.Quaternion; snap: number; omega: THREE.Vector3; fins: number[] };

type Props = {
  data: FinRocketData;
  held: React.RefObject<Held>;
  fin?: number | null;
  onFin?: (index: number | null) => void;
  focus?: string | null;
  onFocus?: (block: string | null) => void;
};

// These are the block names and net assignments in the rocket-recorder recipe.
// KiCad exports the four headers as one assembly. The readout picks a pin and fin within it.
const bank = "Servo outputs (4)";
const signalPath = [["IMU", "BMI088"], ["RP2040 core", "RP2040"], [bank, "J30–33"]];
const signed = (deg: number) => (Math.abs(deg) < 0.05 ? "0.0" : (deg > 0 ? "+" : "−") + Math.abs(deg).toFixed(1)) + "°";
const benches = new WeakMap<Held, Bench>();
const fov = 35;

function activeFin(fin: Props["fin"], focus: Props["focus"]) {
  return fin ?? (focus === bank ? 0 : null);
}

// Board coordinates in millimetres. The servo_headers block starts at (67.5, 6) on the
// recorder's 86 × 21 board, centred on x/z. Each connector runs from signal to +V to GND.
// Mark only the exposed posts, so the sockets and nearby circuitry remain visible.
export function ServoMarker({ fin, focus }: Pick<Props, "fin" | "focus">) {
  const index = activeFin(fin, focus);
  if (index === null) return null;
  return (
    <group scale={0.001}>
      {[0, 1, 2].map(pin => (
        <mesh key={pin} position={[67.5 - 43 + 2.54 * index, 7.18, 6 - 10.5 + 2.54 * pin]}>
          <boxGeometry args={[0.72, 6.04, 0.72]} />
          <meshBasicMaterial color={pin === 0 ? "#adffc8" : "#00dc62"} toneMapped={false} />
        </mesh>
      ))}
    </group>
  );
}

// A short, repeatable input to the same IMU as a drag. Rotate about the chosen fin's radial
// line, transformed from the controller to the held board. The opposing fin answers too.
type Test = { axis: THREE.Vector3; fin: number; elapsed: number; snap: number; prev: THREE.Quaternion };
function tiltTest(h: Held, fin: number): Test {
  const a = fin * Math.PI / 2;
  const axis = new THREE.Vector3(Math.cos(a), Math.sin(a), 0).applyQuaternion(C).applyQuaternion(M);
  h.q.identity();
  h.snap++;
  return { axis, fin, elapsed: 0, prev: h.q.clone(), snap: h.snap };
}

function advance(test: Test, h: Held, dt: number, selected: number | null) {
  // Take the hand off the board as soon as a visitor drags, resets or inspects another block.
  if (test.snap !== h.snap || !test.prev.equals(h.q)) return false;
  if (selected !== test.fin) { h.q.identity(); h.snap++; return false; }
  test.elapsed += dt;
  const t = Math.min(test.elapsed, 3.2);
  const fraction = THREE.MathUtils.smoothstep(Math.min(t, 3.2 - t), 0, 1.1);
  h.q.setFromAxisAngle(test.axis, THREE.MathUtils.degToRad(5 * fraction));
  test.prev.copy(h.q);
  return t < 3.2;
}

export function FinRocketView({ data, held, fin, onFin, focus, onFocus }: Props) {
  const [own, setOwn] = useState<number | null>(null);
  const selected = activeFin(fin === undefined ? own : fin, focus);
  const select = onFin ?? setOwn;
  const [test, setTest] = useState<Test | null>(null);
  const [whole, setWhole] = useState(false);
  const [reset, setReset] = useState(0);
  const reading = useRef<HTMLSpanElement>(null);
  const straighten = () => {
    setTest(null);
    held.current.q.identity();
    held.current.snap++;
  };
  const start = () => {
    const index = selected ?? 0;
    select(index);
    setTest(tiltTest(held.current, index));
  };
  const pick = (i: number) => {
    setWhole(false);
    select(i === selected ? null : i);
    if (i === selected && focus === bank) onFocus?.(null);
  };
  return (
    <div className={styles.bench}>
      <div className={styles.tools}>
        <button onClick={test ? straighten : start} aria-pressed={!!test}>{test ? "Stop test" : "Test tilt"}</button>
        <button onClick={() => setWhole(!whole)}>{whole ? "Fin detail" : "Full rocket"}</button>
        <button onClick={() => { straighten(); onFocus?.(null); select(null); setWhole(false); setReset(reset + 1); }}>Reset</button>
      </div>
      <div className={styles.scene}>
        <Canvas camera={{ fov, near: 0.01, far: 50 }} dpr={[1, 2]}>
          <color attach="background" args={["#090909"]} />
          <Suspense fallback={null}>
            <Stand data={data} held={held} fin={selected} pick={pick} test={test} done={() => setTest(null)}
              reading={reading} whole={whole} />
            <StudioLights />
          </Suspense>
          <BenchCamera fin={selected} whole={whole} reset={reset} rocket={data.rocket} />
        </Canvas>
      </div>
      <div className={styles.caption}>
        {selected === null ? "Pick a fin or drag the board" :
          <>Fin {selected + 1} <span>J{30 + selected} · GPIO{8 + selected}</span> <span ref={reading} /></>}
      </div>
    </div>
  );
}

// Orbit the hinge in detail view. In the full view fit the nose and nozzle, even on a phone.
function BenchCamera({ whole, rocket, fin, reset }: { whole: boolean; rocket: Rocket; fin: number | null; reset: number }) {
  const controls = useRef<React.ComponentRef<typeof OrbitControls>>(null);
  const size = useThree((s) => s.size);
  useLayoutEffect(() => {
    const orbit = controls.current;
    if (!orbit || !size.width || !size.height) return;
    const target = whole ? rocket.length / 2 : rocket.length - rocket.fin.x + 0.015;
    const height = Math.max(whole ? rocket.length * 1.16 : 0.31, 0.29 * size.height / size.width);
    const distance = height / (2 * Math.tan(THREE.MathUtils.degToRad(fov / 2)));
    orbit.target.set(0, target, 0);
    orbit.object.position.set(whole ? 0.85 : 0.56, whole ? 0.06 : 0.42, whole ? 0.56 : 0.85).setLength(distance).add(orbit.target);
    orbit.update();
  }, [whole, rocket, size.width, size.height, reset]);
  useLayoutEffect(() => {
    // Keep the inspected blade on the near side of the tube and clear of the other fins.
    if (!whole && fin !== null) controls.current?.setAzimuthalAngle(Math.atan2(0.56, 0.85) + fin * Math.PI / 2);
  }, [whole, fin, size.width, size.height]);
  const reduced = useMemo(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches, []);
  return <OrbitControls ref={controls} enablePan={false} minDistance={0.19} maxDistance={4} enableDamping={!reduced} dampingFactor={0.2} />;
}

export function FinRocketReadout({ data, held, fin, onFin, focus, onFocus }: Props) {
  const [hud, setHud] = useState({ tilt: 0, spin: 0, fins: [0, 0, 0, 0] });
  useEffect(() => {
    const id = setInterval(() => {
      const b = benches.get(held.current);
      const axis = new THREE.Vector3(0, 0, 1).applyQuaternion(attitude(held.current));
      setHud({
        tilt: THREE.MathUtils.radToDeg(Math.acos(THREE.MathUtils.clamp(axis.z, -1, 1))),
        spin: b ? THREE.MathUtils.radToDeg(b.omega.dot(axis)) : 0,
        fins: b ? [...b.fins] : [0, 0, 0, 0],
      });
    }, 100);
    return () => clearInterval(id);
  }, [held]);
  const { rocket: r, gains: g } = data;
  const perTilt = g.kp / (2 * Math.abs(r.cg - r.fin.x)) / (g.q_min * r.fin.area * r.fin.cl_alpha);
  const selected = activeFin(fin, focus);
  return (
    <section className={styles.readout} aria-label="Fin controller">
      <div className={styles.signal}>
        {signalPath.map(([block, label], i) => (
          <button key={block} aria-pressed={focus === block} onClick={() => onFocus?.(focus === block ? null : block)}
            title={"Inspect " + block}>{i > 0 && <span aria-hidden="true">→ </span>}{label}</button>
        ))}
      </div>
      <div className={styles.rates}><span>Tilt {hud.tilt.toFixed(1)}°</span><span>Spin {hud.spin.toFixed(0)}°/s</span></div>
      {hud.fins.map((value, i) => (
        <button className={styles.row} key={i} aria-pressed={selected === i}
          onClick={() => {
            onFin?.(selected === i ? null : i);
            if (selected === i && focus === bank) onFocus?.(null);
          }}>
          <span>Fin {i + 1}</span><span>GPIO{8 + i}</span><span>J{30 + i}</span>
          <span className={styles.meter} aria-hidden="true">
            <i style={{ left: (50 + 50 * Math.min(0, value) / r.servo.max_deg) + "%", width: 50 * Math.abs(value) / r.servo.max_deg + "%" }} />
          </span>
          <span>{signed(value)}</span>
        </button>
      ))}
      <p>Choose a fin and run Test tilt to see how the opposite pair responds. Drag the board to tilt it, Shift-drag to spin it or double-click to level it.</p>
      <details>
        <summary>Bench settings</summary>
        <p>With no airflow, the controller uses the gain for 15 m/s. Each degree of tilt gives about {perTilt.toFixed(1)}° of fin motion, plus damping as the board turns. The simulated AGFRC C04CLS servos move 60° in 0.09 s and stop at ±{r.servo.max_deg}°. The gains have yet to be tested on hardware.</p>
      </details>
    </section>
  );
}

type StandProps = Pick<Props, "data" | "held"> & {
  fin: number | null;
  pick: (i: number) => void;
  test: Test | null;
  done: () => void;
  reading: React.RefObject<HTMLSpanElement | null>;
  whole: boolean;
};

function Stand({ data, held, fin, pick, test, done, reading, whole }: StandProps) {
  const { rocket, gains, rho } = data;
  const gltf = useGLTF("/models/finrocket.glb", "/draco/");
  const scene = useMemo(() => { const s = gltf.scene.clone(true); s.updateMatrixWorld(true); return s; }, [gltf.scene]);
  const fins = useMemo(() => [0, 1, 2, 3].map((i) => {
    const node = scene.getObjectByName(`fin${i}_j`);
    const blade = scene.getObjectByName(`fin${i}`) as THREE.Mesh<THREE.BufferGeometry, THREE.MeshStandardMaterial>;
    const a = node?.userData.joint_axis as number[] | undefined;
    if (!node || !a || !blade) return null;
    // Never retint the shared GLB paint on the fuselage or another viewer.
    const paint = blade.material;
    const label = new THREE.Box3().setFromObject(node).getCenter(new THREE.Vector3());
    const out = new THREE.Vector3(label.x, 0, label.z).normalize();
    const hinge = node.position.clone();
    label.addScaledVector(out, 0.067);
    return { node, blade, paint, rest: node.quaternion.clone(), axis: new THREE.Vector3(a[0], a[2], -a[1]).normalize(), label, hinge, out };
  }), [scene]);
  const selected = fin === null ? null : fins[fin];
  useLayoutEffect(() => {
    if (!selected) return;
    const { blade, paint } = selected;
    const active = paint.clone();
    active.emissive.set("#00733c");
    blade.material = active;
    return () => { blade.material = paint; active.dispose(); };
  }, [selected]);
  const q = useMemo(() => new THREE.Quaternion(), []);
  useFrame((_, dt) => {
    const h = held.current;
    const step = Math.min(dt, 0.1);
    if (test && !advance(test, h, step, fin)) done();
    let b = benches.get(h);
    if (!b) { b = { prev: attitude(h), snap: h.snap, omega: new THREE.Vector3(), fins: [0, 0, 0, 0] }; benches.set(h, b); }
    const att = attitude(h);
    if (b.snap !== h.snap) { b.snap = h.snap; b.prev.copy(att); b.omega.set(0, 0, 0); }
    // The gyro: the board's turn rate since the last frame, smoothed over about 50 ms.
    const d = att.clone().multiply(b.prev.clone().invert());
    if (d.w < 0) d.set(-d.x, -d.y, -d.z, -d.w);
    const raw = new THREE.Vector3(d.x, d.y, d.z);
    if (raw.lengthSq() > 1e-12 && step > 0) raw.setLength((2 * Math.acos(Math.min(1, d.w))) / step); else raw.set(0, 0, 0);
    b.omega.lerp(raw, Math.min(1, step / 0.05));
    b.prev.copy(att);
    const cmd = command(rocket, gains, att, b.omega, 0, rho);
    const most = rocket.servo.deg_per_s * step;
    b.fins = b.fins.map((x, i) => x + THREE.MathUtils.clamp(cmd[i] - x, -most, most));
    fins.forEach((f, i) => f && f.node.quaternion.copy(q.setFromAxisAngle(f.axis, THREE.MathUtils.degToRad(b.fins[i])).multiply(f.rest)));
    if (fin !== null && reading.current) {
      const text = signed(b.fins[fin]);
      if (reading.current.textContent !== text) reading.current.textContent = text;
    }
  });
  return (
    <>
      <primitive object={scene} onClick={(e: ThreeEvent<MouseEvent>) => {
        if (e.delta > 4) return;
        e.stopPropagation();
        const i = fins.findIndex((f) => f?.node === e.object.parent);
        if (i !== -1) pick(i);
      }} />
      {!whole && selected && (
        <mesh position={selected.hinge.clone().addScaledVector(selected.out, 0.033)}
          quaternion={new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), selected.out)}>
          <cylinderGeometry args={[0.0017, 0.0017, 0.052, 10]} />
          <meshBasicMaterial color="#9affb8" toneMapped={false} />
        </mesh>
      )}
      {!whole && fins.map((f, i) => f && (
        <Html key={i} position={f.label} center zIndexRange={[2, 1]}>
          <button className={styles.marker} aria-label={"Select fin " + (i + 1)} aria-pressed={fin === i} onClick={() => pick(i)}>
            {i + 1}
          </button>
        </Html>
      ))}
      <Grid args={[4, 4]} cellSize={0.05} sectionSize={0.25} cellColor="#222" sectionColor="#333" fadeDistance={3} infiniteGrid />
    </>
  );
}
