import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { Group, WebGLRenderer } from 'three';
import { usePageStore } from '../../store/pageStore';
import { cassini } from '../cassini/timeline';
import { voyager } from '../voyager/timeline';
import { apollo, radio } from '../apollo11/timeline';
import { artemis, launchPhoto } from '../artemis2/timeline';
import type { FlightId } from './ids';
import { chapterAt, type Film, type Shot, type Still } from './timeline';
import { skyMaps, type Maps } from './space';
import styles from './flight.module.css';

const fmt = new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'});
type Scene = { visitor?: Group; render(t: number, visitor?: Group): void; dispose(): void };
type State = { t: number; paused: boolean; status: 'loading' | 'ready' | 'failed'; sound: boolean };
type Asset = { scene?: Scene; failed?: boolean; controller: AbortController; timeout: number };

async function load(shot: Shot, renderer: WebGLRenderer, signal: AbortSignal, id: FlightId, maps: Maps): Promise<Scene> {
  switch (shot) {
    case 'orbiter': return (await import('../cassini/orbiter')).loadOrbiter(renderer, signal);
    case 'voyager': return (await import('../voyager/scene')).loadVoyager(renderer, signal, id === 'voyager1' ? id : 'voyager2');
    case 'sls': return (await import('../artemis2/launch')).loadSLS(renderer, signal, maps);
    case 'saturn': return (await import('../apollo11/launch')).loadSaturn(renderer, signal, maps);
    case 'eagle': return (await import('../apollo11/scene')).loadEagle(renderer, signal, maps);
    case 'orion':
    case 'columbia': return (await import('./return')).loadReturn(renderer, signal, shot, maps);
  }
}

// SolarSystem owns the only clock, animation loop and WebGL context.
// A shot is loaded once, when selected or shortly before its first cut.
export function createFlight(id: FlightId, renderer: WebGLRenderer, first: number, last: number, rate: number) {
  const film = id === 'cassini' ? cassini(first, last) : id === 'apollo11' ? apollo(first, last)
    : id === 'artemis2' ? artemis(first, last) : voyager(id === 'voyager1', first, last);
  const { chapters, clock, duration } = film;
  const maps = skyMaps();
  const assets = new Map<Shot, Asset>();
  const listeners = new Set<() => void>();
  let elapsed = 0;
  let paused = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let painted = -1, width = 0, height = 0;
  let audio: HTMLAudioElement | null = null;
  let frame: State = { t: 0, paused, status: 'loading', sound: false };

  function prepare(shot: Shot) {
    if (assets.has(shot)) return;
    const controller = new AbortController();
    const asset: Asset = { controller, timeout: window.setTimeout(() => {
      asset.failed = true;
      controller.abort();
    }, 25000) };
    assets.set(shot, asset);
    load(shot, renderer, controller.signal, id, maps).then(scene => {
      if (controller.signal.aborted) scene.dispose();
      else asset.scene = scene;
    }).catch(() => { asset.failed = true; }).finally(() => window.clearTimeout(asset.timeout));
  }

  function silence() {
    if (!audio) return;
    audio.onerror = null;
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    audio = null;
  }
  function syncAudio(speed: number) {
    const track = audio;
    if (!track) return;
    const t = elapsed - radio.start;
    if (t < 0 || elapsed >= radio.end || paused || document.hidden || speed < 0.5 || speed > 2) {
      if (!track.paused) track.pause();
      return;
    }
    if (track.playbackRate !== speed) track.playbackRate = speed;
    if (Math.abs(track.currentTime - t) > 0.22) track.currentTime = t;
    if (track.paused) track.play().catch(() => { if (track === audio && !paused && !document.hidden) silence(); });
  }
  const visibility = () => { if (document.hidden) audio?.pause(); };
  document.addEventListener('visibilitychange', visibility);

  const publish = () => {
    const t = Math.floor(elapsed * 4) / 4;
    const { shot, guest } = chapterAt(chapters, t);
    if (shot) prepare(shot);
    const asset = shot && assets.get(shot);
    if (guest) prepare(guest);
    const companion = guest && assets.get(guest);
    const waiting = companion && !companion.scene && !companion.failed;
    let status: State['status'] = 'ready';
    if (waiting || (asset && !asset.scene)) status = asset?.failed ? 'failed' : 'loading';
    if (frame.t === t && frame.paused === paused && frame.status === status && frame.sound === !!audio) return;
    frame = { t, paused, status, sound: !!audio };
    for (const fn of listeners) fn();
  };
  publish();
  const player = {
    subscribe(fn: () => void) { listeners.add(fn); return () => { listeners.delete(fn); }; },
    snapshot: () => frame,
    seek(t: number) { elapsed = t; publish(); },
    toggle() { paused = !paused; if (paused) audio?.pause(); publish(); },
    toggleRadio() {
      if (audio) silence();
      else {
        audio = new Audio(radio.src);
        audio.onerror = () => { silence(); publish(); };
        syncAudio(1);
      }
      publish();
    },
    film, id,
  };

  return {
    panel: <FlightPanel player={player} />,
    advance(dt: number, jump: number | null, secondsPerDay: number) {
      const speed = rate / secondsPerDay;
      if (jump !== null) elapsed = clock.seconds(jump);
      else if (!paused && !document.hidden && frame.status !== 'loading') {
        elapsed = Math.min(duration, elapsed + Math.min(dt, 0.35) * speed);
        const next = chapters.find(c => c.at > elapsed && c.shot);
        if (next?.shot && next.at - elapsed < 5) {
          prepare(next.shot);
          if (next.guest) prepare(next.guest);
        }
      }
      syncAudio(speed);
      publish();
      return clock.date(elapsed);
    },
    finished: () => elapsed >= duration && !paused && !document.hidden,
    draw() {
      const { shot, guest, photo } = chapterAt(chapters, elapsed);
      const asset = shot && assets.get(shot);
      if (!asset?.scene || frame.status === 'loading') { painted = -1; return !!photo || (shot === 'sls' && frame.status === 'failed'); }
      const canvas = renderer.domElement;
      if (elapsed === painted && width === canvas.width && height === canvas.height) return true;
      painted = elapsed;
      width = canvas.width;
      height = canvas.height;
      try {
        const visitor = guest && assets.get(guest)?.scene?.visitor;
        asset.scene.render(elapsed, visitor);
        return true;
      } catch {
        asset.scene.dispose();
        asset.scene = undefined;
        asset.failed = true;
        return false;
      }
    },
    dispose() {
      document.removeEventListener('visibilitychange', visibility);
      silence();
      for (const asset of assets.values()) {
        window.clearTimeout(asset.timeout);
        asset.controller.abort();
        asset.scene?.dispose();
      }
      assets.clear();
      maps.dispose();
      listeners.clear();
    },
  };
}
export type Flight = ReturnType<typeof createFlight>;
type Player = {
  subscribe: (fn: () => void) => () => void;
  snapshot: () => State;
  seek: (t: number) => void;
  toggle: () => void;
  toggleRadio: () => void;
  film: Film;
  id: FlightId;
};

function Archive({ photo, elapsed, paused }: { photo: Still; elapsed: number; paused: boolean }) {
  const [missing, setMissing] = useState(false);
  const [usePoster, setUsePoster] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const clip = video.current;
    if (!clip) return;
    const sync = () => {
      if (paused || document.hidden) clip.pause();
      else if (clip.paused) void clip.play().catch(() => {});
      clip.playbackRate = 2;
      if (Math.abs(clip.currentTime - elapsed * 2) > (paused ? 0.05 : 0.6)) clip.currentTime = elapsed * 2;
    };
    sync();
    document.addEventListener('visibilitychange', sync);
    return () => document.removeEventListener('visibilitychange', sync);
  }, [elapsed, paused]);
  return <figure className={styles.archive}>
    {missing ? <span>Photograph unavailable</span> : photo.video && !usePoster ?
      <video ref={video} src={photo.video} muted playsInline poster={photo.src} aria-label={photo.alt} onError={() => setUsePoster(true)} /> :
      // eslint-disable-next-line @next/next/no-img-element
      <img src={photo.src} alt={photo.alt} onError={() => setMissing(true)} />}
    <figcaption>{photo.label && <>{photo.link
      ? <a href={photo.link} target="_blank" rel="noopener noreferrer">{photo.label} ↗</a>
      : photo.label} · </>}{photo.credit}</figcaption>
  </figure>;
}

function stamp(t: number) {
  return [Math.floor(t / 60), Math.floor(t % 60)].map(n => String(n).padStart(2, '0')).join(':');
}

function FlightPanel({ player }: { player: Player }) {
  const { t, paused, status, sound } = useSyncExternalStore(player.subscribe, player.snapshot);
  const { id, film: { title, duration, chapters, clock, pathSource } } = player;
  const chapter = chapterAt(chapters, t);
  const fallback = chapter.shot === 'sls' && status === 'failed';
  const photo = fallback ? launchPhoto : chapter.photo;
  const local = !!chapter.shot;
  const date = fmt.format(new Date((clock.date(t) - 2440587.5) * 86400000));
  const cassini = id === 'cassini';
  const caption = fallback ? 'Artemis II leaves Pad 39B. The launch model is unavailable.' : local && status !== 'ready'
    ? (status === 'loading' ? 'Loading spacecraft…' : 'Spacecraft unavailable. Continuing on the flight path.')
    : cassini && t >= 79 ? 'End of signal.' : chapter.text;
  return <section className={styles.flight} data-flight={id} data-cassini={cassini ? '' : undefined} aria-label={title + ' mission'}>
    {photo && <Archive key={photo.src} photo={photo} elapsed={t - chapter.at} paused={paused} />}
    {local && status === 'ready' && <div className={styles.shot} style={{ opacity: cassini && t > 77 ? Math.min(1, (t - 77) / 2) : 0 }} />}
    <header>
      <span>{title}</span>
      <span>{date} UTC</span>
    </header>
    <div className={styles.console}>
      <div className={styles.readout}>
        <span className={styles.source}>{photo ? (cassini ? 'DISR archive' : 'NASA archive') : local && status === 'ready' ? 'Illustration' : pathSource ?? 'JPL Horizons'}</span>
        {id === 'apollo11' && t >= radio.start && t < radio.end &&
          <button type="button" aria-pressed={sound} onClick={player.toggleRadio}>Radio {sound ? 'on' : 'off'}</button>}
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
