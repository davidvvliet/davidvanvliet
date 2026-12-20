import { clockFrom, type Film, utc } from '../guided/timeline';

// The ephemeris spans high Earth orbit to late return. The launch, flyby
// and recovery cuts use NASA's flown mission updates, converted from EDT.
// https://www.nasa.gov/blogs/missions/2026/04/06/artemis-ii-flight-day-6-lunar-flyby-updates/
// https://www.nasa.gov/blogs/missions/2026/04/10/artemis-ii-flight-day-10-re-entry-live-updates/
const link = 'https://www.nasa.gov/centers-and-facilities/johnson/artemis-ii-mission-milestones-an-image-and-video-recap/';
const archive = (frame: string, alt: string, credit = 'NASA') => ({
  src: '/missions/artemis2/' + frame + '.webp', alt, credit, link, label: frame.replace('orig', '').toUpperCase(),
});
export function artemis(first: number, last: number): Film {
  return {
    title: 'Artemis II', duration: 94,
    chapters: [
      { at: 0, name: 'Liftoff', text: 'SLS lifts Orion from Pad 39B with Reid Wiseman, Victor Glover, Christina Koch and Jeremy Hansen aboard.',
        photo: archive('nhq202604010230', 'Space Launch System rising above its reflection at Kennedy Space Center', 'NASA/Bill Ingalls') },
      { at: 5, name: 'Integrity', shot: 'orion', text: 'The crew calls their Orion Integrity. Four solar wings on the European Service Module supply its power.' },
      { at: 15, name: 'Outbound', text: 'A burn high above Earth sends the crew around the Moon. The return is built into the curve of the flight path.' },
      { at: 23, name: 'Approach', shot: 'orion', text: 'The Moon fills more of the windows. The crew takes turns at the glass with cameras and voice recorders.' },
      { at: 32, name: 'Sill Life', text: 'This is where the Artemis II crew took the photo I use as my laptop background.',
        photo: { src: '/artemis2-moon.jpg', alt: 'The Moon through an Orion window', credit: 'NASA', label: 'ART002E012278' } },
      { at: 37, name: 'Earthset', shot: 'orion', text: 'Earth slips behind the lunar horizon. Soon the Moon will block the radio link to Houston.' },
      { at: 44, name: 'From Orion', text: 'The crew’s view of Earthset. Across the sunlit crescent, clouds swirl over Australia and Oceania.',
        photo: archive('art002e009288orig', 'A blue and white crescent Earth sinking behind the lunar limb') },
      { at: 49, name: 'Far side', shot: 'orion', text: 'At closest approach the crew is out of radio contact, thousands of kilometres above the far side.' },
      { at: 53, name: 'Eclipse', shot: 'orion', text: 'Now the Moon covers the Sun. From Orion, the solar corona hangs in a ring of light.' },
      { at: 57, name: 'Homeward', text: 'Past the Moon, the flight path bends back to Earth and a narrow corridor through the atmosphere.' },
      { at: 66, name: 'Separation', shot: 'orion', text: 'Orion releases the European Service Module. The crew turns the heat shield into the flight path.' },
      { at: 74, name: 'Entry', shot: 'orion', text: 'The air ahead of the heat shield compresses and heats up. Ionized gas interrupts radio contact.' },
      { at: 81, name: 'Parachutes', shot: 'orion', text: 'Three main parachutes carry Integrity down to the Pacific, off the coast of San Diego.' },
      { at: 89, name: 'Recovery', text: 'Back on Earth. Recovery crews secure the capsule before bringing the astronauts aboard the ship.',
        photo: archive('jsc2026e022267', 'Astronauts in a recovery raft beside Orion with its flotation bags inflated', 'NASA/James Blair') },
    ],
    clock: clockFrom([[0, utc('2026-04-01T22:35:00')], [4.75, utc('2026-04-01T22:37:00')], [5, first],
      [15, utc('2026-04-02T23:49:00')], [23, utc('2026-04-06T18:00:00')], [32, utc('2026-04-06T22:10:17.600')],
      [37, utc('2026-04-06T22:34:00')], [44, utc('2026-04-06T22:41:37.410')], [48.75, utc('2026-04-06T22:44:00')],
      [49, utc('2026-04-06T23:00:00')], [52.75, utc('2026-04-06T23:21:00')], [53, utc('2026-04-07T00:35:00')],
      [57, utc('2026-04-07T01:33:00')], [66, utc('2026-04-10T23:33:00')], [73, last],
      [74, utc('2026-04-10T23:53:00')], [81, utc('2026-04-11T00:04:00')],
      [89, utc('2026-04-11T00:07:00')], [89.25, utc('2026-04-11T01:35:28')], [94, utc('2026-04-11T01:35:33')]]),
  };
}
