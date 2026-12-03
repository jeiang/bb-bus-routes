import { error } from '@sveltejs/kit';
import data from '$lib/data.json';

export function entries() {
  return data.stops.map((stop) => ({ id: String(stop.id) }));
}

export function load({ params }) {
  const stop = data.stops.find((candidate) => String(candidate.id) === params.id);
  if (!stop) error(404, 'No such stop');
  return { stop };
}
