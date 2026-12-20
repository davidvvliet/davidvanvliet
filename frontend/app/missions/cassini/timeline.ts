// Match the first and last frame to the actual samples in public/missions/cassini.json.
// Interior anchors are editorial cuts in UTC, not new trajectory data.
// Arrival and final orbit: https://science.nasa.gov/mission/cassini/the-journey/timeline/
// Separation at 02:00: https://www.esa.int/Science_Exploration/Space_Science/Cassini-Huygens/Huygens_begins_its_final_journey_into_the_unknown
// Descent and contact: Lebreton et al., Nature 438, doi:10.1038/nature04347.
// The camera shows the final parachute, not the entire entry sequence.
import { clockFrom, utc, chapterAt as current, type Film } from '../guided/timeline';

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
  return clockFrom(times.map((t, i) => [t, dates[i]]));
}

export function chapterAt(t: number) { return current(chapters, t); }

const photos = [
  { label: 'PIA07235', credit: 'ESA/NASA/University of Arizona', link: 'https://science.nasa.gov/resource/titan-descent-2/', alt: 'Mosaic of branching channels and plains from the descent camera' },
  { label: 'PIA07232', credit: 'NASA/JPL/ESA/University of Arizona', link: 'https://science.nasa.gov/photojournal/first-color-view-of-titans-surface/', alt: 'Rounded stones on the orange surface of Titan' },
];

export function cassini(first: number, last: number): Film {
  return {
    title: 'Cassini–Huygens', clock: timeline(first, last), duration,
    chapters: chapters.map(ch => {
      const still = ch.at === 49 ? photos[0] : ch.at === 54 ? photos[1] : null;
      if (still) return { ...ch, photo: { ...still, src: `/missions/cassini/${still.label}.jpg` } };
      return ch.at ? { ...ch, shot: 'orbiter' } : ch;
    }),
  };
}
