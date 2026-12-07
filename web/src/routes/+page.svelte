<script>
  import { onDestroy, onMount } from 'svelte';
  import { replaceState } from '$app/navigation';
  import { every, span, nearestStop, haversine, walkMinutes } from '$lib/format.js';
  import { LINES, fit } from '$lib/map.js';
  import { shell, trip, loadStops, plan, setEnd, swap, asEnd, endParam, endFromParam, badges } from '$lib/shell.svelte.js';

  const WALK = '#8b98a3';
  const ROLE = { from: 'start', to: 'destination' };

  const PLANNER_COPY = {
    'no stop near that point': 'No stop is near that point. Pick a stop from the list, or move the pin closer to a road.',
    'stop ids are numbers or lat,lon': 'That point is not a stop. Pick one from the list.',
  };

  let text = $state({ from: '', to: '' });
  let places = $state([]);
  let placeBusy = $state(false);
  let locating = $state(false);
  let locationFailed = $state(false);
  let ready = $state(false);

  const placeCache = new Map();
  let searchToken = 0;

  let query = $derived(shell.picking ? text[shell.picking].trim() : '');
  let matches = $derived(
    query ? shell.stops.filter((stop) => stop.name.toLowerCase().includes(query.toLowerCase())).slice(0, 6) : []
  );
  let option = $derived(trip.options[trip.pick]);
  let pinNear = $derived(shell.pin && shell.stops.length ? nearestStop(shell.stops, shell.pin.lat, shell.pin.lon) : null);
  let errorText = $derived(
    PLANNER_COPY[trip.error] ??
      (trip.error === 'The planner did not answer.'
        ? trip.error
        : 'The planner could not plan that journey. Pick stops from the list.')
  );

  onMount(async () => {
    const stops = await loadStops();
    const params = new URLSearchParams(location.search);
    if (params.has('from') || params.has('to')) {
      trip.from = endFromParam(params.get('from'), stops) || trip.from;
      trip.to = endFromParam(params.get('to'), stops) || trip.to;
      if (/^\d\d:\d\d$/.test(params.get('time') || '')) {
        trip.when = 'at';
        trip.time = params.get('time');
        if (['weekday', 'saturday', 'sunday'].includes(params.get('day'))) trip.day = params.get('day');
      } else if (params.get('when') === 'any') {
        trip.when = 'any';
      }
      plan();
    }
    if (!trip.from) locate({ quiet: true });
    ready = true;
  });

  onDestroy(() => (shell.picking = null));

  // The address bar always names the trip on screen, so it can be shared or reloaded.
  $effect(() => {
    if (!ready) return;
    const params = new URLSearchParams();
    if (trip.from) params.set('from', endParam(trip.from));
    if (trip.to) params.set('to', endParam(trip.to));
    if (trip.when === 'at') {
      params.set('time', trip.time);
      params.set('day', trip.day);
    } else if (trip.when === 'any') {
      params.set('when', 'any');
    }
    const search = params.toString();
    replaceState(search ? '?' + search : location.pathname, {});
  });

  $effect(() => {
    const lines = [];
    const pins = [];
    let points = [];
    if (option) {
      let rides = 0;
      if (option.access) lines.push({ points: [trip.from, option.access.stop], color: WALK, width: 3 });
      for (const leg of option.legs) {
        const ride = leg.type === 'ride';
        lines.push({ id: ride ? leg.route_id : null, points: leg.path, color: ride ? LINES[rides++ % LINES.length] : WALK, width: ride ? 5 : 3 });
        points = points.concat(leg.path);
        if (ride) pins.push({ lat: leg.path[0].lat, lon: leg.path[0].lon, cls: 'small' });
      }
      if (option.egress) lines.push({ points: [option.egress.stop, trip.to], color: WALK, width: 3 });
      points.push(trip.from, trip.to);
    }
    if (trip.from) pins.push({ lat: trip.from.lat, lon: trip.from.lon, cls: 'me' });
    if (trip.to) pins.push({ lat: trip.to.lat, lon: trip.to.lon, cls: 'end', label: trip.to.name });
    if (shell.pin) pins.push({ lat: shell.pin.lat, lon: shell.pin.lon, cls: 'change', label: 'Dropped pin' });
    shell.view = {
      key: option ? ['trip', endParam(trip.from), endParam(trip.to), trip.pick, option.arrive ?? option.minutes].join(':') : 'idle',
      lines,
      pins,
      fit: option ? fit(points) : null
    };
  });

  $effect(() => {
    if (query.length < 3) {
      places = [];
      return;
    }
    const timer = setTimeout(() => lookupPlaces(query), 350);
    return () => clearTimeout(timer);
  });

  // A typed name that is not a stop may still be a place: ask MapKit where it is.
  async function lookupPlaces(value) {
    if (placeCache.has(value)) {
      places = placeCache.get(value);
      return;
    }
    if (!window.mapkit) return;
    const token = ++searchToken;
    placeBusy = true;
    try {
      const region = new window.mapkit.CoordinateRegion(
        new window.mapkit.Coordinate(13.19, -59.54),
        new window.mapkit.CoordinateSpan(0.4, 0.34)
      );
      const search = new window.mapkit.Search({ region });
      const result = await new Promise((resolve, reject) => {
        search.search(value, (error, found) => (error ? reject(error) : resolve(found)));
      });
      const rows = [];
      for (const place of (result && result.places) || []) {
        const coordinate = place.coordinate;
        if (!coordinate) continue;
        const { latitude, longitude } = coordinate;
        if (latitude < 13.0 || latitude > 13.36 || longitude < -59.72 || longitude > -59.38) continue;
        const near = nearestStop(shell.stops, latitude, longitude);
        rows.push({ name: place.name, lat: latitude, lon: longitude, near });
        if (rows.length >= 4) break;
      }
      placeCache.set(value, rows);
      if (token === searchToken) places = rows;
    } catch (cause) {
      if (token === searchToken) places = [];
    } finally {
      if (token === searchToken) placeBusy = false;
    }
  }

  function choose(end) {
    text[shell.picking] = '';
    setEnd(shell.picking, end);
  }

  function edit(which) {
    trip[which] = null;
    trip.options = [];
    trip.error = null;
    text[which] = '';
    shell.picking = which;
  }

  // Defaulting the start to where the visitor is is a convenience, so a refusal is only worth
  // reporting when they asked for their location.
  function locate({ quiet = false } = {}) {
    if (!navigator.geolocation) {
      locationFailed = !quiet;
      return;
    }
    locating = true;
    navigator.geolocation.getCurrentPosition(
      (position) => {
        locating = false;
        setEnd('from', { name: 'Your location', lat: position.coords.latitude, lon: position.coords.longitude });
      },
      () => {
        locating = false;
        locationFailed = !quiet;
      },
      { timeout: 8000 }
    );
  }

  const apart = () => haversine(trip.from.lat, trip.from.lon, trip.to.lat, trip.to.lon);

  const rideIndex = (index) => option.legs.slice(0, index).filter((leg) => leg.type === 'ride').length;
  // The first bus of an option: how often it runs is what a traveller without a departure time needs.
  const lead = (candidate) => candidate.legs.find((leg) => leg.type === 'ride');
  const numbers = (candidate) => candidate.legs.filter((leg) => leg.type === 'ride').map((leg) => leg.route_number);
  const rideWhen = (leg) => (leg.depart ? `${leg.depart} → ${leg.arrive} · ` : '') + `${leg.minutes} min ride`;
</script>

<svelte:head>
  <title>Barbados bus routes</title>
  <meta name="description" content="Plan a bus trip between any two places in Barbados, and see every stop and route on the map." />
</svelte:head>

<h1 class="sr-only">Plan a trip</h1>

<div class="tripbox">
  {#each ['from', 'to'] as which (which)}
    <div class="slot" class:on={shell.picking === which}>
      <span class="dot" class:end={which === 'to'}></span>
      {#if trip[which]}
        <button class="slot-main" onclick={() => edit(which)} aria-label="Change the {ROLE[which]}, now {trip[which].name}">
          <span>
            <b>{trip[which].name}</b>
            <small>{ROLE[which]}{trip[which].id ? '' : ' · walking to the stops nearby'}</small>
          </span>
        </button>
        <span class="slot-change" aria-hidden="true">change</span>
      {:else}
        <input
          bind:value={text[which]}
          onfocus={() => (shell.picking = which)}
          placeholder={which === 'from' ? 'From' : 'To'}
          aria-label={which === 'from' ? 'Start: a stop or a place' : 'Destination: a stop or a place'}
        />
        {#if which === 'from'}
          <button class="slot-change" onclick={locate} disabled={locating}>{locating ? 'locating…' : 'my location'}</button>
        {/if}
      {/if}
    </div>
  {/each}

  <div class="trip-tools">
    <select bind:value={trip.when} onchange={plan} aria-label="When to leave">
      <option value="now">Leave now</option>
      <option value="at">Leave at…</option>
      <option value="any">Any time</option>
    </select>
    {#if trip.when === 'at'}
      <input type="time" bind:value={trip.time} onchange={plan} aria-label="Departure time" />
      <select bind:value={trip.day} onchange={plan} aria-label="Day">
        <option value="weekday">Weekday</option>
        <option value="saturday">Saturday</option>
        <option value="sunday">Sunday</option>
      </select>
    {/if}
    {#if trip.from || trip.to}
      <button class="link" onclick={swap}>Swap</button>
    {/if}
  </div>
</div>

{#if locationFailed}
  <div class="note" role="alert"><strong>Your location is not available.</strong> Allow it in the browser, or pick the start by name or on the map.</div>
{/if}

{#if shell.picking}
  {#if matches.length}
    <div class="label">Stops</div>
    {#each matches as stop (stop.id)}
      <button class="row stop" onclick={() => choose(asEnd(stop))}>
        <span>
          <span class="name">{stop.name}</span>
          <span class="meta">{stop.parish || 'Barbados'}</span>
        </span>
        <span class="right">{stop.numbers.length} routes</span>
      </button>
    {/each}
  {/if}
  {#if places.length}
    <div class="label">Places <em>you walk to the stops nearby</em></div>
    {#each places as place (place.name + place.lat)}
      <button class="row stop" onclick={() => choose({ name: place.name, lat: place.lat, lon: place.lon })}>
        <span>
          <span class="name">{place.name}</span>
          <span class="meta">{place.near.minutes} min walk from {place.near.name}</span>
        </span>
      </button>
    {/each}
  {:else if placeBusy}
    <div role="status">
      <div class="label">Looking for that place</div>
      <div class="skel"></div>
    </div>
  {/if}
  {#if !query}
    <p class="hint">Type a stop or a place, or tap a stop or anywhere on the map to set the {ROLE[shell.picking]}.</p>
  {:else if query.length >= 3 && !matches.length && !places.length && !placeBusy}
    <p class="hint">Nothing found for that. Try a longer name, or tap the map.</p>
  {/if}
{:else if shell.pin}
  <div class="card">
    <h2>Dropped pin</h2>
    {#if pinNear}
      <p class="lede">Nearest stop: {pinNear.name} · {pinNear.minutes} min walk</p>
    {/if}
    <div class="actions">
      <button class="btn" onclick={() => setEnd('from', { name: 'Point on the map', ...shell.pin })}>From here</button>
      <button class="btn primary" onclick={() => setEnd('to', { name: 'Point on the map', ...shell.pin })}>To here</button>
    </div>
    <button class="link" onclick={() => (shell.pin = null)}>Remove the pin</button>
  </div>
{:else if trip.busy}
  <div role="status">
    <div class="label">Planning</div>
    <div class="skel"></div><div class="skel"></div><div class="skel"></div>
  </div>
{:else if trip.error === 'none' && apart() < 1000}
  <div class="note"><strong>Close enough to walk.</strong> {trip.from.name} and {trip.to.name} are about {walkMinutes(apart())} minutes apart on foot, and no bus gets there sooner.</div>
{:else if trip.error === 'none'}
  {#if trip.when === 'any'}
    <div class="empty"><b>No bus journey</b>No bus connects {trip.from.name} and {trip.to.name}. Try a start closer to a main road.</div>
  {:else}
    <div class="empty"><b>No bus journey</b>Nothing connects {trip.from.name} and {trip.to.name} at that time. Try another time, or a start closer to a main road.</div>
  {/if}
{:else if trip.error}
  <div class="empty"><b>Something went wrong</b>{errorText}</div>
{:else if option}
  <div class="label">{trip.options.length === 1 ? 'Journey' : trip.options.length + ' journeys'} <em>door to door</em></div>
  <div class="options">
    {#each trip.options as candidate, index (index)}
      <button class="option" aria-pressed={trip.pick === index} onclick={() => (trip.pick = index)}>
        <b>{span(candidate.minutes)}</b>
        <span class="meta">{candidate.arrive ? 'arrive ' + candidate.arrive : every(lead(candidate)?.headway)}</span>
        <span class="tags">
          {#each numbers(candidate) as number, at (at)}<span class="tag">{number}</span>{/each}
          {#each badges(candidate, trip.options) as badge (badge)}<span class="freq">{badge}</span>{/each}
        </span>
      </button>
    {/each}
  </div>

  {#if option.access}
    <div class="leg">
      <span class="bar walk"></span>
      <div>
        <div class="leg-top"><b>Walk {option.access.minutes} min</b><span>{option.access.metres} m</span></div>
        <div class="leg-main">To {option.access.stop.name}</div>
      </div>
    </div>
  {/if}
  {#each option.legs as leg, index (index)}
    {#if leg.type === 'walk'}
      <div class="leg">
        <span class="bar walk"></span>
        <div>
          <div class="leg-top"><b>Walk {leg.minutes} min</b><span>{leg.metres} m</span></div>
          <div class="leg-main">{leg.from} → {leg.to}</div>
        </div>
      </div>
    {:else}
      <div class="leg">
        <span class="bar" style="--c:{LINES[rideIndex(index) % LINES.length]}"></span>
        <div>
          <div class="leg-top"><b>{leg.route_number}</b><span>{every(leg.headway)}</span></div>
          <div class="leg-main">{leg.from} → <b>{leg.to}</b></div>
          <div class="leg-when">{rideWhen(leg)}</div>
          <a class="link" href={'/route/' + encodeURIComponent(leg.route_id) + '/'}>See the whole route</a>
        </div>
      </div>
    {/if}
  {/each}
  {#if option.egress}
    <div class="leg">
      <span class="bar walk"></span>
      <div>
        <div class="leg-top"><b>Walk {option.egress.minutes} min</b><span>{option.egress.metres} m</span></div>
        <div class="leg-main">{option.egress.stop.name} → {trip.to.name}</div>
      </div>
    </div>
  {/if}
{:else}
  <div class="note">Every dot on the map is a stop. Tap one to see the routes through it, or tap anywhere to start or end a trip there.</div>
{/if}
