// Match the first and last frame to the actual samples in public/missions/cassini.json.
// Interior anchors are editorial cuts in UTC, not new trajectory data.
// Arrival and final orbit: https://science.nasa.gov/mission/cassini/the-journey/timeline/
// Separation at 02:00: https://www.esa.int/Science_Exploration/Space_Science/Cassini-Huygens/Huygens_begins_its_final_journey_into_the_unknown
// Descent and contact: Lebreton et al., Nature 438, doi:10.1038/nature04347.
// The camera shows the final parachute, not the entire entry sequence.
const utc = (iso: string) => Date.parse(iso + 'Z') / 86400000 + 2440587.5;

export const chapters = [
  { at: 0, name: 'Cruise', text: 'Two passes by Venus, then Earth and Jupiter, bend the flight path toward Saturn.' },
  { at: 19, name: 'Saturn', text: 'Cassini enters orbit with Huygens still attached to its side.' },
  { at: 27, name: 'Separation', text: 'After seven years together, Huygens spins free for the coast to Titan.' },
  { at: 36, name: 'Descent', text: 'Under its last parachute, Huygens drops through the haze of Titan.' },
  { at: 49, name: 'Photographs', text: 'Earlier in the descent, Huygens took these 30 images from 13 to 8 km up.' },
  { at: 54, name: 'Touchdown', text: 'The view from the ground. Rounded stones lie just beyond the probe.' },
  { at: 59, name: 'Orbiter', text: 'Cassini stays behind to study Saturn, its moons and the rings.' },
  { at: 67, name: 'Grand Finale', text: 'Cassini keeps its antenna pointed at Earth as it enters the atmosphere.' },
] as const;
export const duration = 80;

export function timeline(first: number, last: number) {
  const dates = [
    first,
    utc('2004-07-01T00:00:00'),
    utc('2004-12-25T02:00:00'),
    utc('2005-01-14T10:00:00'),
    utc('2005-01-14T11:30:00'),
    utc('2005-01-14T11:38:11'),
    utc('2005-01-14T12:00:00'),
    utc('2017-09-15T09:15:00'),
    last,
  ];
  const times = [...chapters.map(c => c.at), duration];
  // Hold on the instant of separation before advancing through the long coast.
  dates.splice(3, 0, dates[2] + 7 / 86400);
  times.splice(3, 0, 34);
  function convert(x: number, from: number[], to: number[]) {
    if (x <= from[0]) return to[0];
    for (let i = 1; i < from.length; i++) {
      if (x <= from[i]) return to[i - 1] + (to[i] - to[i - 1]) * ((x - from[i - 1]) / (from[i] - from[i - 1]));
    }
    return to[to.length - 1];
  }
  return {
    date: (seconds: number) => convert(seconds, times, dates),
    seconds: (jd: number) => convert(jd, dates, times),
  };
}

export function chapterAt(t: number) {
  for (let i = chapters.length - 1; i >= 0; i--) if (t >= chapters[i].at) return chapters[i];
  return chapters[0];
}
