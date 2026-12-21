// Principal organizations for the hardware depicted. These are presentation
// credits. The Blender specs still supply the default logos and gallery order.
// Artwork provenance and references are in scripts/blender/LOGOS.md.
type Mark = { name: string; logo: string; height: number; above?: number; after?: Record<string, number> };
const mark = (name: string, file: string, height: number): Mark => ({ name, logo: "/logos/" + file, height });

const marks = {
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
  boeing: mark("Boeing", "boeing.svg", 15),
  boeingApollo: mark("Boeing", "boeing-wordmark.svg", 7),
  boeingWartime: mark("Boeing", "boeing-totem.png", 28),
  martin: mark("Glenn L. Martin Company", "martin.svg", 28),
  rockwell: mark("North American Rockwell", "north-american-rockwell.svg", 24),
  mcdonnell: mark("McDonnell Douglas", "mcdonnell-douglas.svg", 23),
  ibm: mark("IBM", "ibm-1967.svg", 15),
  grumman: mark("Grumman", "grumman.svg", 30),
  gm: mark("General Motors", "general-motors.svg", 24),
  lockheed: mark("Lockheed Missiles and Space Company", "lockheed.svg", 23),
  perkin: mark("Perkin-Elmer", "perkin-elmer.svg", 7),
  asi: mark("Italian Space Agency", "asi.svg", 22),
  aerospatiale: mark("Aérospatiale", "aerospatiale.png", 23),
  ge: mark("General Electric", "general-electric.svg", 25),
  aerojet: mark("Aerojet Rocketdyne", "aerojet-rocketdyne.svg", 12),
  northrop: mark("Northrop Grumman", "northrop-grumman.svg", 14),
  lockheedMartin: mark("Lockheed Martin", "lockheed-martin.svg", 10),
  airbus: mark("Airbus", "airbus.svg", 11),
  ula: mark("United Launch Alliance", "ula.svg", 16),
  l3harris: mark("L3Harris", "l3harris.svg", 13),
};

type Organization = keyof typeof marks;
type Roles = Partial<Record<Organization, string>>;

const artemis = {
  nasa: "Artemis II",
  esa: "European Service Module",
  lockheedMartin: "Orion spacecraft",
  airbus: "European Service Module prime contractor",
};
const huygens = { esa: "Huygens probe", aerospatiale: "Huygens prime contractor" };

// In display order. Credit the stage and engine builders separately. Use the
// names at the time of the flight, including the 1967 North American merger.
const credits: Record<string, Roles> = {
  "saturn-v": {
    nasa: "Apollo 11", boeingApollo: "S-IC first stage and vehicle integration",
    rockwell: "S-II second stage and command and service modules",
    mcdonnell: "S-IVB third stage", ibm: "Instrument unit",
    rocketdyne: "F-1 and J-2 engines", grumman: "Lunar module",
  },
  columbia: { nasa: "Apollo 11", rockwell: "Command and service modules" },
  eagle: { nasa: "Apollo 11", grumman: "Lunar module" },
  lrv: { nasa: "Apollo 15", boeingApollo: "Lunar rover prime contractor", gm: "Delco Electronics, mobility system" },
  sls: {
    nasa: artemis.nasa, esa: artemis.esa, boeing: "Core stage and upper stage prime contractor",
    northrop: "Solid rocket boosters and Orion abort motors", l3harris: "Aerojet Rocketdyne, RS-25 engines",
    ula: "Interim Cryogenic Propulsion Stage", lockheedMartin: artemis.lockheedMartin, airbus: artemis.airbus,
  },
  // The free-flying model has already shed its launch abort system.
  orion: { ...artemis, aerojet: "Auxiliary engines and crew module thrusters" },
  hubble: {
    nasa: "Hubble Space Telescope", esa: "European science instruments and solar arrays",
    lockheed: "Spacecraft systems and shroud", perkin: "Optical telescope assembly",
  },
  cassini: { nasa: "Cassini-Huygens", jpl: "Cassini orbiter", asi: "High-gain antenna", ...huygens },
  huygens,
  rs25: { nasa: "Space Shuttle program", rocketdyne: "Block II Space Shuttle Main Engine" },
  voyager: { nasa: "Voyager program", jpl: "Spacecraft", ge: "Onboard computers" },
  perseverance: { nasa: "Mars 2020", jpl: "Rover", aerojet: "MMRTG power system" },
  x15: { nasa: "Flight research", naa: "Airframe", thiokol: "Reaction Motors, XLR99 engine" },
  b29: { boeingWartime: "B-29 design", martin: "Enola Gay airframe, Omaha" },
};

export function builders(probe: string, defaults: string[]): Mark[] {
  const roles = credits[probe];
  const keys = (roles ? Object.keys(roles) : defaults).filter((k): k is Organization => Object.hasOwn(marks, k));
  return keys.map((k, i) => {
    const m: Mark = marks[k];
    const role = roles?.[k];
    return { ...m, name: role ? m.name + " · " + role : m.name, above: m.after?.[keys[i - 1]] ?? m.above };
  });
}
