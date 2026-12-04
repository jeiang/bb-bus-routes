import { error } from '@sveltejs/kit';
import data from '$lib/data.json';

export function entries() {
  return data.stops.map((stop) => ({ id: String(stop.id) }));
}

export function load({ params }) {
  const stop = data.stops.find((candidate) => String(candidate.id) === params.id);
  if (!stop) error(404, 'No such stop');
  return {
    stop: { id: stop.id, name: stop.name, parish: stop.parish, lat: stop.lat, lon: stop.lon },
    through: data.routes
      .filter((route) => route.stops.some((call) => call.id === stop.id))
      .map((route) => ({
        id: route.id,
        number: route.number,
        from: route.from,
        to: route.to,
        headway: route.headway,
        path: route.path.length ? route.path : route.stops.map((call) => ({ lat: call.lat, lon: call.lon }))
      }))
  };
}
