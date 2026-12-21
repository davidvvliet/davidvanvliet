// Voyager 1 electrical output in watts. Connect three historical estimates
// (PDS INSTHOST, NSSDCA, NASA RPS) without extrapolating past November 2023.
export function powerAt(year: number) {
  const y = Math.min(2023, Math.max(1977, year));
  return Math.round(y <= 1997 ? 475 - (y - 1977) * 7 : 335 - (y - 1997) * 110 / 26);
}

export const equipment = {
  radio: ["Radio", "Two transponders share the job of receiving commands and returning data to Earth."],
  transponder: ["Transponder", "A second receiver and transmitter provide a backup radio link."],
  ccs: ["CCS", "The Computer Command Subsystem runs stored sequences on two 18-bit processors with 4K words each."],
  aacs: ["AACS", "The Attitude and Articulation Control Subsystem keeps the antenna pointed at Earth. Each 18-bit computer holds 4K words."],
  fds: ["FDS", "The Flight Data Subsystem collects science and engineering data. Its two 16-bit computers each have about 8K words."],
  recorder: ["Tape recorder", "Eight tape tracks store science data for later transmission. One track can hold twelve images."],
  science: ["Science", "Instrument electronics interface with sensors on the booms and the moving scan platform."],
  power: ["Power", "Three generators on the outboard boom supply the instruments, heaters and computers in parallel."],
  tank: ["Hydrazine tank", "A titanium sphere in the centre of the bus holds propellant for attitude control."],
  structure: ["Spacecraft bus", "The ten sides of the aluminium frame form bays around the central tank."],
};

export function describe(id: string) {
  const [key, side] = id.split("_");
  const [name, detail] = equipment[key as keyof typeof equipment] ?? [id, ""];
  return { name: side ? name + " " + side.toUpperCase() : name, detail };
}

export type Signal = { from: string; to: string; start: number | null; elapsed: number };
export const stepTime = 2400;

// Small teaching model. The error, correction, tape sample and bit layout
// are synthetic. The widths and the +/-0.05 degree reference are documented.
export function sequence(tape: boolean, bank: "a" | "b", value: number) {
  const ccs = "ccs_" + bank, aacs = "aacs_" + bank, fds = "fds_" + bank;
  const corrected = Math.abs(value) > 50;
  const sample = tape ? value * 0x1123 : corrected ? Math.trunc(value / 4) : value;
  const bits = (n: number, width: number) => (n & ((1 << width) - 1)).toString(2).padStart(width, "0");
  const command = tape ? "play track " + value : "check pointing";
  return [
    { to: "radio", title: "Uplink", readout: "S-band  /  16 bit/s", text: "The radio receives a request from Earth to " + command + "." },
    { to: ccs, title: "Command", readout: bits(value, 18), text: "The command computer decodes the request and calls the stored sequence." },
    tape
      ? { to: "recorder", title: "Playback", readout: "Track " + value + "  /  7.2 kbit/s", text: "The recorder reads a sample from the selected track for the flight data computer." }
      : { to: aacs, title: "Attitude", readout: bits(sample, 18), text: corrected
        ? `Drift exceeds ±0.05°. A simulated correction reduces the error to ${(sample / 1000).toFixed(3)}°.`
        : "Drift stays within ±0.05°. The attitude computer holds off on a correction." },
    { to: fds, title: "Telemetry", readout: bits(sample, 16), text: "The flight data computer formats the " + (tape ? "recorded sample" : "residual pointing error") + " as a 16-bit word." },
    { to: "radio", title: "Downlink", readout: "X-band  /  0x" + (sample & 0xffff).toString(16).padStart(4, "0").toUpperCase(), text: "The transmitter sends the formatted data back to Earth through the high-gain antenna." },
  ];
}
