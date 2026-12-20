import { useState, useSyncExternalStore } from 'react';
import type { WebGLRenderer } from 'three';
import { usePageStore } from '../../store/pageStore';
import { chapterAt, chapters, duration, timeline } from './timeline';
import { loadOrbiter } from './orbiter';
import styles from './flight.module.css';

type Orbiter = Awaited<ReturnType<typeof loadOrbiter>>;
const photos = [
  { id: 'PIA07235', credit: 'ESA/NASA/University of Arizona', slug: 'resource/titan-descent-2', alt: 'Mosaic of branching channels and plains from the descent camera' },
  { id: 'PIA07232', credit: 'NASA/JPL/ESA/University of Arizona', slug: 'photojournal/first-color-view-of-titans-surface', alt: 'Rounded stones on the orange surface of Titan' },
];
const fmt = new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'});

// One clock, one animation loop, one WebGL context. SolarSystem owns all three.
// Film time is reversible. Seeking never spawns timers, requests or new scenes.
export function createFlight(renderer: WebGLRenderer, first: number, last: number, rate: number) {
  const clock = timeline(first, last);
  const controller = new AbortController();
  let orbiter: Orbiter | undefined;
  let status: 'loading' | 'ready' | 'failed' = 'loading';
  let elapsed = 0;
  let paused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let painted = -1, width = 0, height = 0;
  let frame: ReturnType<Player['snapshot']> = { t: 0, paused, status };
  const listeners = new Set<() => void>();
  const publish = () => {
    // Limit React and accessibility updates to four per second.
    const t = Math.floor(elapsed * 4) / 4;
    if (frame.t === t && frame.paused === paused && frame.status === status) return;
    frame = { t, paused, status };
    for (const fn of listeners) fn();
  };
  const player = {
    subscribe(fn: () => void) { listeners.add(fn); return () => { listeners.delete(fn); }; },
    snapshot: () => frame,
    seek(t: number) { elapsed = t; publish(); },
    toggle() { paused = !paused; publish(); },
    clock,
  };
  const timeout = window.setTimeout(() => controller.abort(), 25000);
  loadOrbiter(renderer, controller.signal).then(scene => {
    if (controller.signal.aborted) { scene.dispose(); status = 'failed'; return; }
    orbiter = scene;
    status = 'ready';
  }).catch(() => { status = 'failed'; }).finally(() => window.clearTimeout(timeout));

  return {
    panel: <FlightPanel player={player} />,
    advance(dt: number, jump: number | null, secondsPerDay: number) {
      if (jump !== null) elapsed = clock.seconds(jump);
      else if (!paused && !document.hidden && !(elapsed >= 19 && status === 'loading')) {
        elapsed = Math.min(duration, elapsed + Math.min(dt, 0.35) * rate / secondsPerDay);
      }
      publish();
      return clock.date(elapsed);
    },
    // A true result replaces the normal solar draw, avoiding a second pass.
    holding: () => paused || document.hidden,
    draw() {
      if (elapsed < 19 || !orbiter) { painted = -1; return false; }
      const canvas = renderer.domElement;
      if (elapsed === painted && width === canvas.width && height === canvas.height) return true;
      painted = elapsed;
      width = canvas.width;
      height = canvas.height;
      if (elapsed >= 49 && elapsed < 59) return true; // The archive fills the viewport.
      try {
        orbiter.render(elapsed);
        return true;
      } catch {
        orbiter.dispose();
        orbiter = undefined;
        status = 'failed';
        return false;
      }
    },
    dispose() {
      window.clearTimeout(timeout);
      controller.abort();
      orbiter?.dispose();
      listeners.clear();
    },
  };
}
export type Flight = ReturnType<typeof createFlight>;
type Player = {
  subscribe: (fn: () => void) => () => void;
  snapshot: () => {t: number; paused: boolean; status: string};
  seek: (t: number) => void;
  toggle: () => void;
  clock: ReturnType<typeof timeline>;
};

function Archive({ photo }: { photo: (typeof photos)[number] }) {
  const [missing, setMissing] = useState(false);
  return <figure className={styles.archive}>
    {missing ? <span>Photograph unavailable</span> :
      // eslint-disable-next-line @next/next/no-img-element
      <img src={`/missions/cassini/${photo.id}.jpg`} alt={photo.alt} onError={() => setMissing(true)} />}
    <figcaption><a href={`https://science.nasa.gov/${photo.slug}/`} target="_blank" rel="noopener noreferrer">
      {photo.id} ↗</a> · {photo.credit}</figcaption>
  </figure>;
}

function stamp(t: number) {
  return [Math.floor(t / 60), Math.floor(t % 60)].map(n => String(n).padStart(2, '0')).join(':');
}

function FlightPanel({ player }: { player: Player }) {
  const { t, paused, status } = useSyncExternalStore(player.subscribe, player.snapshot);
  const chapter = chapterAt(t);
  const photo = chapter.at === 49 ? photos[0] : chapter.at === 54 ? photos[1] : null;
  const local = t >= 19 && !photo;
  const date = fmt.format(new Date((player.clock.date(t) - 2440587.5) * 86400000));
  const caption = local && status !== 'ready'
    ? (status === 'loading' ? 'Loading spacecraft…' : 'Spacecraft unavailable. Continuing on the flight path.')
    : t >= 79 ? 'End of signal.' : chapter.text;
  return <section className={styles.flight} data-cassini="" aria-label="Cassini–Huygens mission">
    {photo && <Archive key={photo.id} photo={photo} />}
    {local && status === 'ready' && <div className={styles.shot} style={{ opacity: t > 77 ? Math.min(1, (t - 77) / 2) : 0 }} />}
    <header>
      <span>Cassini–Huygens</span>
      <span>{date}</span>
    </header>
    <div className={styles.console}>
      <div className={styles.readout}>
        <span className={styles.source}>{photo ? 'DISR archive' : local && status === 'ready' ? 'Illustration' : 'JPL Horizons'}</span>
        <span aria-hidden="true">{stamp(t)} / {stamp(duration)}</span>
      </div>
      <div aria-live="polite">{caption}</div>
      <div className={styles.timeline}>
        <div className={styles.track} aria-hidden="true">
          <span style={{width: (100 * t / duration) + '%'}} />
          {chapters.slice(1).map(c => <i key={c.at} style={{left: (100 * c.at / duration) + '%'}} />)}
        </div>
        <input type="range" min={0} max={duration} step={0.25} value={t} aria-label="Mission progress"
          aria-valuetext={chapter.name + ', ' + stamp(t) + ', ' + date} onChange={e => player.seek(e.target.valueAsNumber)} />
      </div>
      <div className={styles.controls}>
        <button type="button" onClick={player.toggle}>{paused ? 'Resume' : 'Pause'}</button>
        <select aria-label="Jump to chapter" value={chapter.at} onChange={e => player.seek(Number(e.target.value))}>
          {chapters.map(c => <option key={c.at} value={c.at}>{c.name}</option>)}
        </select>
        <button type="button" onClick={() => usePageStore.getState().endMission()}>Exit</button>
      </div>
    </div>
  </section>;
}
