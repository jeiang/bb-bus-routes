// What the shell shares between the map and whichever surface is in the panel.

import { goto } from '$app/navigation';

// An area is a district: wide enough to hold a town, narrow enough to stay walkable.
const AREA_METRES = 1200;

export const shell = $state({
  stops: [],
  routes: [],
  // What the map draws (see map.js).
  view: null,
  hover: null,
  pin: null,
  mapFailed: false,
  // 'plan' builds a trip; 'browse' opens a stop, a route or an area to read.
  surface: 'plan',
  // The phone sheet, in three steps. Desktop ignores it.
  snap: 'half',
  // Which end of the trip the next result fills, and the text being typed for it.
  picking: 'from',
  query: '',
  // What MapKit found for that text; shared so either surface can show it.
  places: [],
  placesBusy: false,
  // What the Browse surface is showing: null, or { kind: 'stop' | 'route' | 'area', ... }.
  browse: null,
  // The leg of the open option whose stops are showing, by index into its legs.
  leg: null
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

export function loadAll() {
  loading ??= Promise.all([
    fetch('/api/stops').then((response) => response.json()),
    fetch('/api/routes').then((response) => response.json())
  ])
    .then(([stops, routes]) => {
      shell.stops = stops.stops;
      shell.routes = routes.routes;
    })
    .catch(() => {});
  return loading;
}

export const endParam = (end) =>
  end.area ? 'area:' + end.lat.toFixed(5) + ',' + end.lon.toFixed(5) + ',' + end.metres : end.id ? String(end.id) : end.lat.toFixed(5) + ',' + end.lon.toFixed(5);

export function endFromParam(value, stops) {
  if (!value) return null;
  if (value.startsWith('area:')) {
    const [lat, lon, metres] = value.slice(5).split(',').map(Number);
    if (![lat, lon, metres].every(Number.isFinite)) return null;
    return { name: 'Area on the map', lat, lon, metres, area: true };
  }
  if (value.includes(',')) {
    const [lat, lon] = value.split(',').map(Number);
    return Number.isFinite(lat) && Number.isFinite(lon) ? { name: 'Point on the map', lat, lon } : null;
  }
  const stop = stops.find((candidate) => candidate.id === Number(value));
  return stop ? asEnd(stop) : null;
}

export const asEnd = (stop) => ({ id: stop.id, name: stop.name, lat: stop.lat, lon: stop.lon });

// The planner needs a day to know which routes run; the search covers them all, so
// this only names the one a timed plan would use.
function today() {
  const now = new Date();
  return now.getDay() === 0 ? 'sunday' : now.getDay() === 6 ? 'saturday' : 'weekday';
}

let request = 0;

/// Plan the trip, keeping the legs of the option at `at` and nothing more.
export async function plan(at = trip.pick) {
  const mine = ++request;
  trip.error = null;
  if (!trip.from || !trip.to) return;
  trip.busy = true;
  const query = new URLSearchParams({
    from: endParam(trip.from),
    to: endParam(trip.to),
    day: today(),
    at: String(at),
    // A journey has no departure to plan for, so the search returns every way to make it.
    anytime: '1'
  });
  try {
    const response = await fetch('/api/plan?' + query);
    const body = await response.json();
    if (mine !== request) return;
    if (body.error) trip.error = body.error;
    else if (!body.options.length) trip.error = 'none';
    else {
      trip.options = body.options;
      trip.pick = at;
    }
  } catch (cause) {
    if (mine === request) trip.error = 'The planner did not answer.';
  } finally {
    if (mine === request) trip.busy = false;
  }
}

/// Show the legs of one option, asking for them only if they are not already here.
export function pickOption(index) {
  trip.pick = index;
  shell.leg = null;
  if (!trip.options[index]?.legs) plan(index);
}

export function setEnd(which, end) {
  if (which === 'from') trip.from = end;
  else trip.to = end;
  trip.options = [];
  trip.pick = 0;
  shell.leg = null;
  shell.pin = null;
  shell.query = '';
  shell.places = [];
  if (!trip.from) shell.picking = 'from';
  else if (!trip.to) shell.picking = 'to';
  else shell.picking = null;
  if (trip.from && trip.to) plan(0);
}

export function swap() {
  [trip.from, trip.to] = [trip.to, trip.from];
  trip.options = [];
  shell.leg = null;
  plan(0);
}

export function clear() {
  trip.from = null;
  trip.to = null;
  trip.options = [];
  trip.pick = 0;
  trip.error = null;
  shell.picking = 'from';
  shell.pin = null;
  shell.query = '';
  shell.places = [];
}

/// A stop's own view is a page, so it can be shared and the browser can go back to it.
export function openStop(stop) {
  goto('/stop/' + stop.id + '/');
}

export function openRoute(route) {
  goto('/route/' + encodeURIComponent(route.id) + '/');
}

/// An area is not a page: it is what the Browse surface found at a point.
export function openArea(place) {
  goto('/?surface=browse&area=' + place.lat.toFixed(5) + ',' + place.lon.toFixed(5) + '&name=' + encodeURIComponent(place.name));
}

/// The stops an area holds, nearest first.
export function areaFor(place) {
  const yard = (stop) =>
    Math.round(111320 * Math.hypot(stop.lat - place.lat, (stop.lon - place.lon) * Math.cos((place.lat * Math.PI) / 180)));
  return shell.stops
    .map((stop) => ({ ...stop, metres: yard(stop) }))
    .filter((stop) => stop.metres <= AREA_METRES)
    .sort((a, b) => a.metres - b.metres);
}

export const endForArea = (area) => ({
  name: area.place.name,
  lat: area.place.lat,
  lon: area.place.lon,
  metres: AREA_METRES,
  area: true
});

// Which of the options is best at what; a badge only when one option alone holds it.
export function badges(option, options) {
  if (options.length < 2) return [];
  const out = [];
  const award = (label, value, all) => {
    const low = Math.min(...all);
    if (value === low && all.filter((other) => other === low).length === 1) out.push(label);
  };
  award('Fastest', option.minutes, options.map((other) => other.minutes));
  award('Fewest changes', option.rides, options.map((other) => other.rides));
  award('Least walking', option.walk_minutes, options.map((other) => other.walk_minutes));
  return out;
}
