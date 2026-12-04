import data from '$lib/data.json';

export function load() {
  return {
    routes: data.routes.map((route) => ({
      id: route.id,
      number: route.number,
      from: route.from,
      to: route.to,
      headway: route.headway,
      duration: route.duration,
      stops: route.stops.length
    }))
  };
}
