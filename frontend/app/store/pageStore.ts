import { create } from "zustand";
import { persist } from "zustand/middleware";

interface PageState {
  /** Current route, mirrored from the URL by the site shell ("/" is explore). */
  view: string;
  setView: (path: string) => void;
  /** Route a terminal command asked for; the site shell navigates. `seq` increments so repeats fire. */
  navRequest: { path: string; seq: number } | null;
  openPath: (path: string) => void;
  /** Each photo's URL slug, in order (set by the site shell; for the `photos` command). */
  photoSlugs: string[];
  setPhotoSlugs: (slugs: string[]) => void;
  /** Body the solar system should fly to. `seq` increments so repeat requests fire. */
  focusRequest: { name: string; seq: number } | null;
  requestFocus: (name: string) => void;
  /** Simulated Julian date, published by the scene a few times a second. */
  simJD: number;
  setSimJD: (jd: number) => void;
  /** Trace a mission's trajectory (id from MISSIONS), or null to clear. */
  trackRequest: { id: string | null; seq: number; guided: boolean } | null;
  requestTrack: (id: string | null, guided?: boolean) => void;
  /** `launch aether`: the Aether launch runs in the main view instead of the solar system's own camera. */
  aetherLaunch: boolean;
  setAetherLaunch: (on: boolean) => void;
  /** The clock rate before the first `launch`: mission time only lasts the mission, so
   *  endMission() puts it back and returns the date to today (any `date` or `time` change made
   *  during it is dropped). Null when no mission is running. */
  beforeMission: { rate: number } | null;
  setBeforeMission: (before: { rate: number } | null) => void;
  /** Clear the mission and return to today, at the rate from before it. */
  endMission: () => void;
  /** The `footprint` view: the farthest craft's full paths, drawn at once. Cleared by `launch` and `reset`. */
  footprintShown: boolean;
  setFootprintShown: (on: boolean) => void;
  /** Free-running mission videos still playing in the terminal; a finished mission ends only after them. */
  missionVideos: number;
  addMissionVideo: (delta: number) => void;
  /** Request to jump the clock to a Julian date. */
  dateRequest: { jd: number; seq: number } | null;
  requestDate: (jd: number) => void;
  apolloVisible: boolean; // Apollo landing-site dots on the Moon (hidden `apollo` command)
  setApolloVisible: (visible: boolean) => void;
  starsVisible: boolean;
  setStarsVisible: (visible: boolean) => void;
  orbitsHighlighted: boolean; // orbit rings drawn bright white instead of faint gray
  setOrbitsHighlighted: (on: boolean) => void;
  scaleMode: "true" | "compact"; // true: exact ratios; compact: distances squeezed toward parents
  setScaleMode: (mode: "true" | "compact") => void;
  secondsPerDay: number; // real seconds per simulated Earth day; every motion scales with it
  setSecondsPerDay: (seconds: number) => void;
  /** Steps ahead in the puzzle sequence for this browser only (hidden `puzzle` command). Survives `reset`. */
  puzzleOffset: number;
  nextPuzzle: () => void;
  /** Restore every persisted setting to its default. */
  resetSettings: () => void;
  /** Lines pushed to the terminal from elsewhere (e.g. the scene). `seq` increments per push. */
  terminalPush: { lines: string[]; seq: number } | null;
  pushTerminalLines: (lines: string[]) => void;
  /** A command the terminal types out and enters, as if clicked, showing `lines` as its output
   *  instead of running it (the scene already acted on it). `seq` increments per request. */
  terminalType: { command: string; lines: string[]; seq: number } | null;
  typeTerminalCommand: (command: string, lines: string[]) => void;
  /** True while a mission transcript is playing in real time: the terminal hides its prompt. */
  transcriptPlaying: boolean;
  setTranscriptPlaying: (on: boolean) => void;
}

/** Defaults for the settings that persist to local storage. */
export const DEFAULT_SETTINGS = {
  starsVisible: true,
  orbitsHighlighted: true,
  scaleMode: "compact" as const,
  secondsPerDay: 10,
};

export const usePageStore = create<PageState>()(
  persist(
    (set) => ({
  view: "/",
  setView: (path) => set({ view: path }),
  navRequest: null,
  photoSlugs: [],
  setPhotoSlugs: (slugs) => set({ photoSlugs: slugs }),
  openPath: (path) => set((state) => ({ navRequest: { path, seq: (state.navRequest?.seq ?? 0) + 1 } })),
  focusRequest: null,
  requestFocus: (name) =>
    set((state) => ({ focusRequest: { name, seq: (state.focusRequest?.seq ?? 0) + 1 } })),
  ...DEFAULT_SETTINGS,
  setStarsVisible: (visible) => set({ starsVisible: visible }),
  setOrbitsHighlighted: (on) => set({ orbitsHighlighted: on }),
  setScaleMode: (mode) => set({ scaleMode: mode }),
  setSecondsPerDay: (seconds) => set({ secondsPerDay: seconds }),
  puzzleOffset: 0,
  nextPuzzle: () => set((state) => ({ puzzleOffset: state.puzzleOffset + 1 })),
  resetSettings: () => set({ ...DEFAULT_SETTINGS }),
  simJD: 0,
  setSimJD: (jd) => set({ simJD: jd }),
  beforeMission: null,
  setBeforeMission: (before) => set({ beforeMission: before }),
  endMission: () => {
    const s = usePageStore.getState();
    s.requestTrack(null);
    s.setAetherLaunch(false);
    if (s.beforeMission) {
      s.setSecondsPerDay(s.beforeMission.rate);
      // Today, not the sim date at launch: the default clock runs fast, so that one is
      // often months ahead by the time a mission starts.
      s.requestDate(Date.now() / 86400000 + 2440587.5);
      s.setBeforeMission(null);
    }
  },
  footprintShown: false,
  setFootprintShown: (on) => set({ footprintShown: on }),
  missionVideos: 0,
  addMissionVideo: (delta) => set((state) => ({ missionVideos: Math.max(0, state.missionVideos + delta) })),
  trackRequest: null,
  requestTrack: (id, guided = false) => set((state) => ({ trackRequest: { id, guided, seq: (state.trackRequest?.seq ?? 0) + 1 } })),
  aetherLaunch: false,
  setAetherLaunch: (on) => set({ aetherLaunch: on }),
  dateRequest: null,
  requestDate: (jd) => set((state) => ({ dateRequest: { jd, seq: (state.dateRequest?.seq ?? 0) + 1 } })),
  apolloVisible: false,
  setApolloVisible: (visible) => set({ apolloVisible: visible }),
  transcriptPlaying: false,
  setTranscriptPlaying: (on) => set({ transcriptPlaying: on }),
  terminalPush: null,
  pushTerminalLines: (lines) =>
    set((state) => ({ terminalPush: { lines, seq: (state.terminalPush?.seq ?? 0) + 1 } })),
  terminalType: null,
  typeTerminalCommand: (command, lines) =>
    set((state) => ({ terminalType: { command, lines, seq: (state.terminalType?.seq ?? 0) + 1 } })),
    }),
    {
      name: "explore-settings",
      // Only preferences persist. The view lives in the URL; focus requests and the clock rate are per-visit.
      partialize: (s) => ({
        starsVisible: s.starsVisible,
        orbitsHighlighted: s.orbitsHighlighted,
        scaleMode: s.scaleMode,
        puzzleOffset: s.puzzleOffset,
      }),
    }
  )
);
