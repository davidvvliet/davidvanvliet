import { Command } from "../types";
import { run } from "../run";
import { register } from "../registry";
import { usePageStore } from "../../store/pageStore";
import { MISSIONS } from '../../missions';

const launch: Command = {
  name: "launch",
  category: "explore",
  description: "Launch a mission and trace its path",
  execute: (args) => {
    const store = usePageStore.getState();
    const arg = args.join(" ").toLowerCase();
    if (!arg) {
      // One line per program; missions of the same program list their numbers in the second column.
      const crewed = (m: (typeof MISSIONS)[number]) => /^(apollo|artemis)/.test(m.id);
      const proposed = (m: (typeof MISSIONS)[number]) => /^lyra/.test(m.id);
      const rows = (list: typeof MISSIONS) => {
        // Each number launches its mission; a program with no numbers is itself the mission.
        const programs = new Map<string, { id: string; number: string | null }[]>();
        for (const m of list) {
          const match = m.name.match(/^(.*?)\s+([0-9]+[a-z]?|[IVX]+)$/);
          const program = match ? match[1] : m.name;
          programs.set(program, [...(programs.get(program) ?? []), { id: m.id, number: match ? match[2] : null }]);
        }
        return [...programs].map(([program, missions]) => {
          const numbered = missions.filter((m) => m.number);
          const name = numbered.length ? program : run(`launch ${missions[0].id}`, program);
          return `__COL__${name}__COL__${numbered.map((m) => run(`launch ${m.id}`, m.number!)).join("  ")}`;
        });
      };
      return [
        `__DIM__Usage: launch <mission> | ${run("launch off", "off")}`,
        "",
        "__DIM__Manned:",
        ...rows(MISSIONS.filter(crewed)),
        "",
        "__DIM__Unmanned:",
        ...rows(MISSIONS.filter((m) => !crewed(m) && !proposed(m))),
        "",
        "__DIM__Proposed:",
        ...rows(MISSIONS.filter(proposed)),
        `__COL__Altair Aether__COL__${run("launch aether", "aether")}`,
      ];
    }
    if (arg === "off") {
      store.endMission(); // back to the date and clock rate from before the launch
      return ["Mission cleared."];
    }
    if (arg === "aether" || arg === "altair aether") {
      // Not a path in the solar system: the launch page's own scene, run in the main view.
      store.endMission();
      store.openPath("/");
      store.setFootprintShown(false);
      store.setAetherLaunch(true);
      return [`__GRAY__Launching Altair Aether from the Moon's south pole. Use "${run("launch off", "launch off")}" to go back.`];
    }
    store.setAetherLaunch(false);
    const mission = MISSIONS.find((m) => m.id === arg.replace(/\s+/g, "") || m.name.toLowerCase() === arg);
    if (!mission) return [`Unknown mission: ${args.join(" ")}. Type "${run("launch")}" to see the list.`];
    store.openPath("/");
    store.setFootprintShown(false); // one picture at a time
    if (store.scaleMode !== "true") store.setScaleMode("true"); // flybys only line up at true scale
    if (!store.orbitsHighlighted) store.setOrbitsHighlighted(true); // paths make the flybys readable
    // Remember the pre-mission date and rate once; launching another mission keeps the originals.
    if (store.beforeMission === null) store.setBeforeMission({ rate: store.secondsPerDay });
    store.requestTrack(mission.id);
    const note = mission.note ? [mission.note] : [];
    if (mission.secondsPerDay) {
      store.setSecondsPerDay(mission.secondsPerDay);
      if (mission.id === "cassini") {
        return [
          "Cassini–Huygens · 1997–2017",
          "__DIM__The flight follows JPL Horizons. Close-ups are illustrated, with photographs from Huygens.",
          `__GRAY__Jump to a chapter in the viewer or use "${run("launch off")}" to return.`,
        ];
      }
      const ms = Math.round(mission.secondsPerDay * 1000);
      const shown = ms < 1000 ? `${ms}ms` : `${mission.secondsPerDay}s`;
      return [`__GRAY__Launching ${mission.name}. One Earth day now takes ${shown}. Use "${run("time")}" to change it.`, ...note];
    }
    return [`__GRAY__Launching ${mission.name}. Use "${run("time")}" to speed up the clock.`, ...note];
  },
  complete: (args) => (args.length <= 1 ? [...MISSIONS.map((m) => m.id), "aether", "off"] : []),
};

register(launch);
