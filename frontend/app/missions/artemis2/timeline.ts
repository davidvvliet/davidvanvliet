import { clockFrom, type Film, utc } from '../guided/timeline';

// The ephemeris spans high Earth orbit to late return. The launch, flyby
// and recovery cuts use NASA's flown mission updates, converted from EDT.
// https://www.nasa.gov/blogs/missions/2026/04/01/live-artemis-ii-launch-day-updates/
// Upper stage timing is approximate, from https://www.nasa.gov/artemis-ii-press-kit/
// https://www.nasa.gov/blogs/missions/2026/04/06/artemis-ii-flight-day-6-lunar-flyby-updates/
// https://www.nasa.gov/blogs/missions/2026/04/10/artemis-ii-flight-day-10-re-entry-live-updates/
const link = 'https://www.nasa.gov/centers-and-facilities/johnson/artemis-ii-mission-milestones-an-image-and-video-recap/';
const archive = (frame: string, alt: string, credit = 'NASA') => ({
  src: '/missions/artemis2/' + frame + '.webp', alt, credit, link, label: frame.replace('orig', '').toUpperCase(),
});

export const launchPhoto = archive('nhq202604010230', 'Space Launch System rising above its reflection at Kennedy Space Center', 'NASA/Bill Ingalls');
// Offset of the original free-flight and re-entry camera track.
export const orionOffset = 35;

export function artemis(first: number, last: number): Film {
  const met = (seconds: number) => utc('2026-04-01T22:35:00') + seconds / 86400;
  return {
    title: 'Artemis II', duration: 129,
    chapters: [
      { at: 0, name: 'Pad 39B', shot: 'sls', text: 'Reid Wiseman, Victor Glover, Christina Koch and Jeremy Hansen are aboard Orion. Four RS-25 engines start below them.' },
      { at: 4, name: 'Liftoff', shot: 'sls', text: 'The two solid boosters ignite. The Space Launch System lifts Orion clear of the tower at Kennedy Space Center.' },
      { at: 10, name: 'Max Q', shot: 'sls', text: 'SLS breaks the sound barrier and passes through the greatest aerodynamic pressure of the flight.' },
      { at: 14.5, name: 'Booster separation', shot: 'sls', text: 'Just over two minutes in, the empty boosters fall away. The four engines on the orange core keep firing.' },
      { at: 19, name: 'Tower jettison', shot: 'sls', text: 'Three panels fall away from the service module. A small rocket pulls the abort tower and protective cover off Orion.' },
      { at: 24, name: 'Core separation', shot: 'sls', text: 'The four engines shut down. The core drops back, revealing the single engine on the upper stage.' },
      { at: 30, name: 'High Earth orbit', shot: 'sls', guest: 'orion', text: 'With Orion’s four solar wings open, the upper stage fires again to lift the far end of the orbit.' },
      { at: 35.5, name: 'Free flight', shot: 'sls', guest: 'orion', text: 'Orion separates. The crew will use the spent upper stage as a target to practice flying the spacecraft by hand.' },
      { at: 40, name: 'Integrity', shot: 'orion', text: 'The crew calls their Orion Integrity. Four solar wings on the European Service Module supply its power.' },
      { at: 50, name: 'Outbound', text: 'A burn high above Earth sends the crew around the Moon. The return is built into the curve of the flight path.' },
      { at: 58, name: 'Approach', shot: 'orion', text: 'The Moon fills more of the windows. The crew takes turns at the glass with cameras and voice recorders.' },
      { at: 67, name: 'Sill Life', text: 'This is where the Artemis II crew took the photo I use as my laptop background.',
        photo: { src: '/artemis2-moon.jpg', alt: 'The Moon through an Orion window', credit: 'NASA', label: 'ART002E012278' } },
      { at: 72, name: 'Earthset', shot: 'orion', text: 'Earth slips behind the lunar horizon. Soon the Moon will block the radio link to Houston.' },
      { at: 79, name: 'From Orion', text: 'The crew’s view of Earthset. Across the sunlit crescent, clouds swirl over Australia and Oceania.',
        photo: archive('art002e009288orig', 'A blue and white crescent Earth sinking behind the lunar limb') },
      { at: 84, name: 'Far side', shot: 'orion', text: 'At closest approach the crew is out of radio contact, thousands of kilometres above the far side.' },
      { at: 88, name: 'Eclipse', shot: 'orion', text: 'Now the Moon covers the Sun. From Orion, the solar corona hangs in a ring of light.' },
      { at: 92, name: 'Homeward', text: 'Past the Moon, the flight path bends back to Earth and a narrow corridor through the atmosphere.' },
      { at: 101, name: 'Separation', shot: 'orion', text: 'Orion releases the European Service Module. The crew turns the heat shield into the flight path.' },
      { at: 109, name: 'Entry', shot: 'orion', text: 'The air ahead of the heat shield compresses and heats up. Ionized gas interrupts radio contact.' },
      { at: 116, name: 'Parachutes', shot: 'orion', text: 'Three main parachutes carry Integrity down to the Pacific, off the coast of San Diego.' },
      { at: 124, name: 'Recovery', text: 'Back on Earth. Recovery crews secure the capsule before bringing the astronauts aboard the ship.',
        photo: archive('jsc2026e022267', 'Astronauts in a recovery raft beside Orion with its flotation bags inflated', 'NASA/James Blair') },
    ],
    clock: clockFrom([
      [0, met(-10)], [1.5, met(-6.36)], [4, met(0)], [9.75, met(7)], [10, met(48)],
      [11, met(56)], [12, met(72)], [14.5, met(129)], [19, met(187)], [20.5, met(193)],
      [24, met(475)], [25, met(482)], [26, met(494)], [29.75, met(508)],
      [30, met(6477)], [33.75, met(7450)], [35, first], [35.5, met(12255)],
      [40, met(16800)],
      [50, utc('2026-04-02T23:49:00')], [58, utc('2026-04-06T18:00:00')], [67, utc('2026-04-06T22:10:17.600')],
      [72, utc('2026-04-06T22:34:00')], [79, utc('2026-04-06T22:41:37.410')], [83.75, utc('2026-04-06T22:44:00')],
      [84, utc('2026-04-06T23:00:00')], [87.75, utc('2026-04-06T23:21:00')], [88, utc('2026-04-07T00:35:00')],
      [92, utc('2026-04-07T01:33:00')], [101, utc('2026-04-10T23:33:00')], [108, last],
      [109, utc('2026-04-10T23:53:00')], [116, utc('2026-04-11T00:04:00')],
      [124, utc('2026-04-11T00:07:00')], [124.25, utc('2026-04-11T01:35:28')], [129, utc('2026-04-11T01:35:33')]]),
  };
}
