import { useEffect, useMemo, useRef, useState } from "react";
import { describe, powerAt, sequence, stepTime, type Signal } from "./voyager";
import styles from "./voyager.module.css";

type Props = {
  inside: boolean;
  ready: boolean;
  send: (signal?: Signal) => void;
  focus: string | null;
  inspect: (part: string | null) => void;
};

export default function VoyagerPanel(props: Props) {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    // The references column may have been scrolled before switching views.
    panel.current?.closest("aside")?.scrollTo(0, 0);
  }, [props.inside]);
  return <section ref={panel} className={styles.panel}>
    {props.inside ? <Computers {...props} /> : <Power />}
  </section>;
}

const idle = { index: 0, elapsed: 0, start: null as number | null };

function Computers({ ready, send, focus, inspect }: Props) {
  const [tape, setTape] = useState(false);
  const [bank, setBank] = useState<"a" | "b">("a");
  const [drift, setDrift] = useState(84);
  const [track, setTrack] = useState(3);
  const [active, setActive] = useState(false);
  const [clock, setClock] = useState(idle);
  const { index, elapsed, start } = clock;
  const running = start !== null;
  const value = tape ? track : drift;
  const steps = useMemo(() => sequence(tape, bank, value), [tape, bank, value]);
  const done = index === steps.length - 1 && elapsed === stepTime;
  const step = steps[index];
  const unit = describe(focus ?? step.to);
  // Only step boundaries update React. Three interpolates the moving signal.
  useEffect(() => {
    if (!ready || !active) { send(undefined); return; }
    send({ from: steps[index - 1]?.to ?? "antenna", to: steps[index].to, start, elapsed });
    if (start === null) return;
    const timer = setTimeout(() => {
      setClock(index + 1 === steps.length ? { index, start: null, elapsed: stepTime }
        : { index: index + 1, start: performance.now(), elapsed: 0 });
    }, Math.max(0, stepTime - elapsed - (performance.now() - start)));
    return () => clearTimeout(timer);
  }, [ready, active, steps, index, elapsed, start, send]);
  function play() {
    setActive(true);
    if (start !== null) {
      setClock({ index, elapsed: Math.min(stepTime, elapsed + performance.now() - start), start: null });
    } else {
      inspect(null);
      setClock({ ...(done ? idle : clock), start: performance.now() });
    }
  }
  function select(next: number, trace = false) {
    setActive(trace);
    inspect(null);
    setClock({ ...idle, index: next });
  }
  return <>
    <div className={styles.heading}>Voyager / Flight computers</div>
    <div className={styles.row}>
      <button aria-pressed={!tape} onClick={() => { setTape(false); select(0); }}>Pointing</button>
      <button aria-pressed={tape} onClick={() => { setTape(true); select(0); }}>Tape playback</button>
      <span className={styles.spacer} />
      {(["a", "b"] as const).map(b => <button key={b} aria-label={"Computer set " + b.toUpperCase()} aria-pressed={bank === b}
        onClick={() => { setBank(b); select(0); }}>{b.toUpperCase()}</button>)}
    </div>
    <label className={styles.row}>
      {tape ? "Track" : "Drift"}
      <input type="range" min={tape ? 1 : -120} max={tape ? 8 : 120} value={value}
        onChange={e => { (tape ? setTrack : setDrift)(+e.target.value); select(0); }} />
      <output>{tape ? track + " / 8" : (drift / 1000).toFixed(3) + "°"}</output>
    </label>
    <div className={styles.steps}>
      {steps.map((s, i) => <button key={i} onClick={() => select(i, true)} aria-pressed={i === index}
        aria-label={s.title + " · " + describe(s.to).name} title={s.title}>{s.to === "recorder" ? "DTR" : describe(s.to).name}</button>)}
    </div>
    <div aria-live="polite">
      <div className={styles.row}><span>0{index + 1} / {step.title}</span><span className={styles.word}>{step.readout}</span></div>
      <div className={styles.text}>{step.text}</div>
    </div>
    <div className={styles.row}>
      <button disabled={!ready} onClick={play}>{!ready ? "Loading…" : running ? "Pause" : done ? "Replay" : elapsed ? "Resume" : "Run"}</button>
      <button disabled={!ready} onClick={() => select((index + 1) % steps.length, true)}>Step</button>
      <button disabled={!ready} onClick={() => select(0)}>Reset</button>
      <button className={styles.inspect} onClick={() => inspect(focus ? null : step.to)}>{focus ? "Zoom out" : "Inspect"}</button>
    </div>
    <div><span className={styles.heading}>{unit.name}</span> · {unit.detail}</div>
    <div className={styles.note}>Illustrative bay positions, data and timing. A and B select one of each computer pair.</div>
  </>;
}

function Power() {
  const [year, setYear] = useState(1997);
  const [load, setLoad] = useState(300);
  const watts = powerAt(year);
  const margin = watts - load;
  const colour = margin < 0 ? "#ff795c" : margin < 12 ? "#ffbf66" : "#00ff00";
  return <>
    <div className={styles.heading}>Voyager 1 / Electrical power</div>
    <div className={styles.row}>
      {[1977, 1997, 2023].map(y => <button key={y} aria-pressed={year === y} onClick={() => setYear(y)}>{y}</button>)}
      <span className={styles.spacer} />{watts} W
    </div>
    <label className={styles.row}>Year<input min={1977} max={2023} type="range" value={year} onChange={e => setYear(+e.target.value)} /><output>{year}</output></label>
    <label className={styles.row}>Load<input min={0} max={475} type="range" value={load} onChange={e => setLoad(+e.target.value)} /><output>{load} W</output></label>
    <div className={styles.budget} aria-hidden="true">
      <span style={{ width: Math.min(watts, load) / 4.75 + "%" }} />
      <span style={{ width: Math.abs(margin) / 4.75 + "%", background: colour }} />
    </div>
    <div className={styles.row} style={{ color: colour }}>
      <span>{margin < 0 ? "Power deficit" : margin < 12 ? "Below reserve" : "Power margin"}</span><output>{Math.abs(margin)} W</output>
    </div>
    <div>The three RTGs convert heat from plutonium-238 into electricity. Together they supplied about 475 W at launch. The original power budget kept 12 W in reserve.</div>
    <div className={styles.note}>Estimated output between historical readings. Adjust the simulated load to see when it exceeds supply.</div>
  </>;
}
