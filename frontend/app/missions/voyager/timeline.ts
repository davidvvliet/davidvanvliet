import { clockFrom, type Film, utc } from '../guided/timeline';

// Encounter dates, photo credits and the precision of the image timestamps are
// documented with the trajectory cues in ../voyager1.ts and ../voyager2.ts.
// https://science.nasa.gov/mission/voyager/voyager-1/
// https://science.nasa.gov/mission/voyager/voyager-2/
export function voyager(one: boolean, first: number, last: number): Film {
  const title = one ? 'Voyager 1' : 'Voyager 2';
  const photo = (name: string, alt: string, credit = 'NASA/JPL') => ({
    src: '/voyager' + (one ? '1' : '2') + '-' + name + '.jpg', alt, credit,
  });
  const shared = [
    { at: 0, name: 'Departure', text: one
      ? 'Voyager 1 leaves Earth sixteen days after its twin. The faster route will get it to Jupiter first.'
      : 'Voyager 2 goes first. A rare alignment puts all four giant planets within reach of one spacecraft.' },
    { at: 9, name: 'Golden Record', shot: 'voyager', text: one
      ? 'The engraved cover tells a finder how to play the record. The map locates the Sun among fourteen pulsars.'
      : 'There are two of these records in space. Each carries music, greetings and the sounds of Earth.' },
    { at: 19, name: 'Jupiter', shot: 'voyager', text: one
      ? 'A thin ring around Jupiter turns up in a long exposure. A stranger discovery waits on Io.'
      : 'Four months apart, the two Voyagers watch Jupiter’s storms rearrange the cloud bands.' },
    one
      ? { at: 28, name: 'Io', text: 'Above the limb of Io, a plume. The first eruption ever seen on another world.', photo: photo('io-plume', 'Volcanic plume rising above the edge of Io') }
      : { at: 28, name: 'Europa', text: 'Fractures cross Europa’s ice for hundreds of kilometres. Almost no impact craters interrupt them.', photo: photo('europa', 'Long fractures across the icy surface of Europa') },
    { at: 33, name: 'Saturn', shot: 'voyager', text: one
      ? 'The close pass by Titan bends Voyager 1 out of the plane of the planets.'
      : 'Saturn’s gravity turns the flight path toward Uranus. No spacecraft has been there yet.' },
    one
      ? { at: 43, name: 'Crescent', text: 'Four days past Saturn, Voyager looks back. We never see Saturn as a crescent from Earth.', photo: photo('saturn-crescent', 'Crescent Saturn casting a shadow across its rings') }
      : { at: 43, name: 'Enceladus', text: 'On Enceladus, cratered terrain gives way to surprisingly smooth plains.', photo: photo('enceladus', 'Bright, partly cratered surface of Enceladus') },
  ] as const;
  if (one) return {
    title, duration: 75,
    chapters: [...shared,
      { at: 48, name: 'Last look', shot: 'voyager', text: 'The camera platform turns back toward the Sun for a family portrait of the planets.' },
      { at: 56, name: 'Pale Blue Dot', text: 'Earth takes up less than a pixel. When I was younger I had this as a massive glass print in my bedroom.', photo: photo('pale-blue-dot', 'Earth in a ray of scattered sunlight', 'NASA/JPL-Caltech') },
      { at: 62, name: 'Interstellar', shot: 'voyager', text: 'Voyager 1 crosses the heliopause. The solar wind gives way to the space between stars.' },
      { at: 69, name: 'Outbound', shot: 'voyager', text: 'The cameras are off. The dish still points home.' },
    ],
    clock: clockFrom([[0, first], [9, first + 260], [19, 2443930], [28, 2443937.75], [32.75, 2443938.0035],
      [33, 2444556], [42, 2444556.4896], [43, 2444560], [47.75, 2444560.1],
      [48, 2447936.6], [56, 2447936.7], [61.75, 2447936.71],
      [62, utc('2012-08-25T00:00:00')], [69, utc('2012-08-25T23:00:00')], [75, last]]),
  };
  return {
    title, duration: 91,
    chapters: [...shared,
      { at: 48, name: 'Uranus', shot: 'voyager', text: 'At Uranus the whole system is tipped on its side. The rings face Voyager almost head-on.' },
      { at: 58, name: 'The crescent', text: 'One day out, looking back at Uranus from a million kilometres away.', photo: photo('uranus-crescent', 'Narrow blue crescent of Uranus') },
      { at: 63, name: 'Neptune', shot: 'voyager', text: 'A pass over Neptune’s north pole sends Voyager south toward Triton.' },
      { at: 73, name: 'Cloud tops', text: 'High clouds cast long shadows onto a deeper cloud deck on Neptune.', photo: photo('neptune-clouds', 'White clouds and their shadows on blue Neptune') },
      { at: 78, name: 'Interstellar', shot: 'voyager', text: 'Six years after its twin, Voyager 2 crosses the heliopause, this time south of the planets.' },
      { at: 85, name: 'Outbound', shot: 'voyager', text: 'A second line out of the solar wind. Both Voyagers carry the same sounds of Earth.' },
    ],
    clock: clockFrom([[0, first], [9, first + 330], [19, 2444063.75], [28, 2444064.25], [32.75, 2444064.4375],
      [33, 2444834], [43, 2444842], [47.75, 2444842.49], [48, 2446455], [56, 2446455.25],
      [58, 2446456], [62.75, 2446456.1], [63, 2447763.5], [73, 2447763.5799], [77.75, 2447763.6632],
      [78, utc('2018-11-05T00:00:00')], [85, utc('2018-11-05T23:00:00')], [91, last]]),
  };
}
