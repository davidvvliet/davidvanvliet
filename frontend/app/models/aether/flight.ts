// All distances in metres, times in seconds. terrain.py generates the inputs from
// scripts/blender/specs/aether.json along with the cut for this particular shot.
import mission from "./mission.json";

export const { radius: R, gm: GM, apoapsis: R_A, acceleration: ACC, brake: BRAKE, speed: V, track: TRACK } = mission;
export const T_SHOT = V / ACC;
export const DV = Math.sqrt(GM / R_A) - V * R / R_A;
export const BURN_S = Math.round(mission.wetMass * DV / mission.thrust);
export const HALF_S = Math.PI * Math.sqrt(((R + R_A) / 2) ** 3 / GM);
export const PERIOD_MIN = 2 * Math.PI * Math.sqrt(R_A ** 3 / GM) / 60;

// Screen time starts at −PREP for the service arm to clear. Hold the first
// 350 ms of separation for 3.5 s before compressing the rest of the coast.
export const PREP = 1.6, SLOW = 3.5, SEP = 6, COAST = 12, BURN = 8, ROLL = 3, REVEAL = 4, ACT = 13, AFTER = 30;
export const P_COAST = T_SHOT + SEP, P_BURN = P_COAST + COAST, P_REVEAL = P_BURN + BURN;
export const P_ACT = P_REVEAL + REVEAL, TOTAL = P_ACT + ACT, T_IN = T_SHOT + HALF_S + BURN_S;
export const chapters = { Launch: -PREP, Separation: T_SHOT - 1, Burn: P_BURN, Wings: P_ACT };
export const RAMP = 6;
const BASE = 0.1;
export const RATE = BASE + (HALF_S - BASE * (SEP + COAST)) / (SEP + COAST - SLOW - RAMP / 2);

// Integral of the smoothstep rate ramp. The ramp and the slow shot must fit
// in exactly HALF_S of mission time, even when the viewer skips to the burn.
function gained(t: number) {
  if (t <= 0) return 0;
  if (t >= RAMP) return t - RAMP / 2;
  const x = t / RAMP;
  return RAMP * (x ** 3 - x ** 4 / 2);
}

export function missionSeconds(t: number) {
  if (t <= T_SHOT) return t;
  if (t < P_BURN) return T_SHOT + BASE * (t - T_SHOT) + (RATE - BASE) * gained(t - T_SHOT - SLOW);
  if (t < P_REVEAL) return T_SHOT + HALF_S + (t - P_BURN) / BURN * BURN_S;
  if (t < TOTAL) return T_IN + t - P_REVEAL;
  return T_IN + TOTAL - P_REVEAL + (t - TOTAL) * AFTER;
}

export function sledStation(missionTime: number) {
  if (missionTime < T_SHOT) return 0.5 * ACC * Math.max(missionTime, 0) ** 2;
  const t = Math.min(missionTime - T_SHOT, V / BRAKE);
  return TRACK + V * t - 0.5 * BRAKE * t * t;
}
