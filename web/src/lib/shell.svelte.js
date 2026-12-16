// What the shell shares between the map and whichever page is in the panel.

// view: what the current page wants drawn (see map.js). hover: the id of a route line to emphasise.
// picking: 'from' or 'to' while the next tap on the map fills that end of the trip.
// pin: a point tapped on the map that has not been given a role yet.
export const shell = $state({
  stops: [],
  view: null,
  hover: null,
  picking: null,
  pin: null,
  mapFailed: false,
  navigated: false,
  filter: { stops: '', routes: '' }
});

// An end is a stop { id, name, lat, lon } or a point { name, lat, lon }.
export const trip = $state({
  from: null,
  to: null,
  options: [],
  pick: 0,
  busy: false,
  error: null
});

let loading = null;

export function loadStops() {
  loading ??= fetch('/api/stops')
    .then((response) => response.json())
    .then((body) => (shell.stops = body.stops))
    .catch(() => []);
  return loading;
}

export const endParam = (end) => (end.id ? String(end.id) : end.lat.toFixed(5) + ',' + end.lon.toFixed(5));

export function endFromParam(value, stops) {
  if (!value) return null;
  if (value.includes(',')) {
    const [lat, lon] = value.split(',').map(Number);
    return Number.isFinite(lat) && Number.isFinite(lon) ? { name: 'Point on the map', lat, lon } : null;
  }
  const stop = stops.find((candidate) => candidate.id === Number(value));
  return stop ? asEnd(stop) : null;
}

export const asEnd = (stop) => ({ id: stop.id, name: stop.name, lat: stop.lat, lon: stop.lon });

// The planner needs a day to know which routes run; it is the day the visitor is planning on.
function today() {
  const now = new Date();
  return now.getDay() === 0 ? 'sunday' : now.getDay() === 6 ? 'saturday' : 'weekday';
}

let request = 0;

export async function plan() {
  const mine = ++request;
  trip.options = [];
  trip.pick = 0;
  trip.error = null;
  if (!trip.from || !trip.to) return;
  trip.busy = true;
  const query = new URLSearchParams({ from: endParam(trip.from), to: endParam(trip.to), day: today() });
  // A journey has no departure to plan for, so the search returns every way to make it.
  query.set('anytime', '1');
  try {
    const response = await fetch('/api/plan?' + query);
    const body = await response.json();
    if (mine !== request) return;
    if (body.error) trip.error = body.error;
    else if (!body.options.length) trip.error = 'none';
    else trip.options = body.options;
  } catch (cause) {
    if (mine === request) trip.error = 'The planner did not answer.';
  } finally {
    if (mine === request) trip.busy = false;
  }
}

export function setEnd(which, end) {
  trip[which] = end;
  shell.picking = null;
  shell.pin = null;
  plan();
}

export function swap() {
  [trip.from, trip.to] = [trip.to, trip.from];
  plan();
}

export function clear() {
  trip.from = null;
  trip.to = null;
  trip.options = [];
  trip.pick = 0;
  trip.error = null;
  shell.picking = null;
  shell.pin = null;
}

export const walkMetres = (option) =>
  option.legs.filter((leg) => leg.type === 'walk').reduce((sum, leg) => sum + leg.metres, 0) +
  (option.access ? option.access.metres : 0) +
  (option.egress ? option.egress.metres : 0);

// Which of the options is best at what; a badge only when it tells options apart.
export function badges(option, options) {
  if (options.length < 2) return [];
  const out = [];
  const award = (label, value, all) => {
    const low = Math.min(...all);
    if (value === low && all.some((other) => other > low)) out.push(label);
  };
  award('Fastest', option.minutes, options.map((other) => other.minutes));
  award('Fewest changes', option.rides, options.map((other) => other.rides));
  award('Least walking', walkMetres(option), options.map(walkMetres));
  return out;
}
