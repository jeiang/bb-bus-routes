import { error } from '@sveltejs/kit';
import data from '$lib/data.json';

export function entries() {
  return data.routes.map((route) => ({ id: route.id }));
}

export function load({ params }) {
  const route = data.routes.find((candidate) => candidate.id === params.id);
  if (!route) error(404, 'No such route');
  return { route };
}
