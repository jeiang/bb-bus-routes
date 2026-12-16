// One ranked list over stops, route directions and places. A row says what kind it
// is, so no section can push another below the fold.

const STOP_EXACT = 100;
const ROUTE_EXACT = 95;
const STOP_PREFIX = 90;
const ROUTE_PREFIX = 85;
const STOP_WORD = 80;
const STOP_PART = 70;
const PLACE = 65;
const STOP_ROUTE = 40;

export const RESULT_LIMIT = 12;

function stopScore(stop, needle) {
  const name = stop.name.toLowerCase();
  if (name === needle) return STOP_EXACT;
  if (name.startsWith(needle)) return STOP_PREFIX;
  if (name.includes(' ' + needle)) return STOP_WORD;
  if (name.includes(needle)) return STOP_PART;
  if (stop.numbers.some((number) => number.toLowerCase().startsWith(needle))) return STOP_ROUTE;
  return 0;
}

function routeScore(route, needle) {
  const number = route.number.toLowerCase();
  if (number === needle) return ROUTE_EXACT;
  if (number.startsWith(needle)) return ROUTE_PREFIX;
  const ends = (route.from + ' ' + route.to).toLowerCase();
  if (ends.includes(needle)) return STOP_ROUTE;
  return 0;
}

/// Every match for what was typed, best first, whatever kind it is.
export function searchAll(stops, routes, places, value) {
  const needle = value.trim().toLowerCase();
  if (!needle) return [];
  const rows = [];
  for (const stop of stops) {
    const score = stopScore(stop, needle);
    if (score) rows.push({ kind: 'stop', score, stop });
  }
  for (const route of routes) {
    const score = routeScore(route, needle);
    if (score) rows.push({ kind: 'route', score, route });
  }
  for (const place of places) rows.push({ kind: 'area', score: PLACE, place });
  const label = (row) =>
    row.kind === 'stop' ? row.stop.name : row.kind === 'route' ? row.route.number : row.place.name;
  return rows
    .sort((a, b) => b.score - a.score || label(a).length - label(b).length || label(a).localeCompare(label(b)))
    .slice(0, RESULT_LIMIT);
}
