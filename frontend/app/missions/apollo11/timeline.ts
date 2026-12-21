import { clockFrom, type Film, utc } from '../guided/timeline';

// Table 3-I (elapsed times from 13:32 UTC) supplements the reconstructed
// trajectory, which only begins at translunar injection.
// https://www.nasa.gov/wp-content/uploads/static/apollo50th/pdf/A11_MissionReport.pdf#page=18
// Radio is a mono excerpt of public/apollo11-landing.webm, seconds 495–521.
// At 68 s cut to the air-to-ground call (0.3–5.3 s, -4 dB) from NASA:
// https://www.nasa.gov/wp-content/uploads/2015/01/569462main_eagle_has_landed.mp3
// Contact light at source 516 s lands at film 63 s. See ../apollo11.ts.
export const radio = { start: 42, end: 73, src: '/missions/apollo11/descent.mp3' };
export function apollo(first: number, last: number): Film {
  const launch = utc('1969-07-16T13:32:00');
  const met = (h: number, m: number, s: number) => launch + (3600 * h + 60 * m + s) / 86400;
  return {
    title: 'Apollo 11', duration: 119, pathSource: 'Reconstructed path',
    chapters: [
      { at: 0, name: 'Liftoff', shot: 'saturn', text: 'Five F‑1 engines lift the Saturn V off Pad 39A. Armstrong, Collins and Aldrin are strapped in near the top.' },
      { at: 8, name: 'Staging', shot: 'saturn', text: 'The first stage falls away. Five hydrogen engines take over above the Atlantic.' },
      { at: 14, name: 'Columbia', shot: 'columbia', text: 'On the way to the Moon, Columbia turns around to retrieve Eagle from the third stage.' },
      { at: 23, name: 'Outbound', text: 'Docked nose to nose, Columbia and Eagle coast toward the Moon.' },
      { at: 31, name: 'Undocking', shot: 'eagle', text: 'Armstrong and Aldrin fly Eagle away from Columbia. Collins stays in lunar orbit.' },
      { at: 42, name: 'Approach', shot: 'eagle', text: 'The last seconds of descent. Armstrong flies past the boulders, looking for a clear patch.' },
      { at: 55, name: 'Dust', shot: 'eagle', text: 'Dust races out under the lander. The crew watches for the light that says a probe has touched.' },
      { at: 63, name: 'Contact', shot: 'eagle', text: '“Contact light.” Aldrin calls it. Armstrong shuts down the descent engine.' },
      { at: 68, name: 'Tranquility', shot: 'eagle', text: '“Houston, Tranquility Base here. The Eagle has landed.”' },
      { at: 73, name: 'First step', text: 'Six and a half hours later, Armstrong steps off the footpad and onto the Moon.',
        photo: { src: '/apollo11-step.jpg', video: '/apollo11-step.webm', alt: 'Armstrong steps down from the lunar module', credit: 'NASA · restored television footage · 2×' } },
      { at: 80, name: 'Ascent', shot: 'eagle', text: 'Eagle’s cabin lifts off. The descent stage becomes the launch pad, left in the Sea of Tranquility.' },
      { at: 91, name: 'Rendezvous', shot: 'columbia', guest: 'eagle', text: 'Collins waits in Columbia. The smaller half of Eagle brings his crewmates back to orbit.' },
      { at: 97, name: 'Homeward', text: 'All three astronauts are back inside Columbia. One long burn sends them home.' },
      { at: 101, name: 'Separation', shot: 'columbia', text: 'The service module drops away. Only the command module has a heat shield.' },
      { at: 107, name: 'Entry', shot: 'columbia', text: 'Heat shield first, Columbia hits the atmosphere at nearly 11 kilometres per second.' },
      { at: 113, name: 'Pacific', shot: 'columbia', text: 'Three main parachutes slow Columbia for splashdown in the Pacific Ocean.' },
    ],
    clock: clockFrom([[0, launch], [6, met(0, 0, 28)], [8, met(0, 2, 42)], [13.75, met(0, 3, 12)],
      [13.9, first], [14, met(3, 17, 5)], [23, met(3, 24, 4)], [30, 2440422.2235], [31, met(100, 12, 0)],
      [41.75, met(102, 33, 5)], [42, 2440423.3456 - 21 / 86400], [63, 2440423.3456],
      [67.75, 2440423.3456 + 4.75 / 86400], [68, 2440423.34581], [72.75, 2440423.3459],
      [73, 2440423.62248], [79.75, 2440423.62248 + 13.5 / 86400], [80, 2440424.24584],
      [88, met(124, 30, 0)], [91, met(127, 50, 0)], [96.75, met(128, 3, 0)], [97, 2440424.70535],
      [101, met(194, 49, 13)], [107, 2440427.19104], [113, met(195, 13, 0)], [119, last]]),
  };
}
