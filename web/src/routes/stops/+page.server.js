import data from '$lib/data.json';

export function load() {
  return {
    stops: data.stops.map((stop) => ({
      id: stop.id,
      name: stop.name,
      parish: stop.parish,
      numbers: stop.numbers
    }))
  };
}
