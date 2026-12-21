// Shared by terminal commands and direct links. Never execute URL text as a command.
const films = ['cassini', 'voyager1', 'voyager2', 'apollo11', 'artemis2'] as const;
export type FlightId = typeof films[number];
export function flightId(name: string) {
  const key = name.toLowerCase().replace(/\s+/g, '');
  if (key === 'voyager') return 'voyager1';
  if (key === 'sls' || key === 'spacelaunchsystem' || key === 'orion' || key === 'artemis' || key === 'artemisii') return 'artemis2';
  if (key === 'columbia' || key === 'saturnv' || key === 'saturn-v' || key === 'csm') return 'apollo11';
  return films.find(id => id === key);
}
