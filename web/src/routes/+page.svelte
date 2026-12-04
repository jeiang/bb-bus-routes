<script>
  import { onMount } from 'svelte';
  import MapView from '$lib/Map.svelte';
  import { LINES, fit } from '$lib/map.js';
  import { every, plural, span, nearestStop, haversine, walkMinutes } from '$lib/format.js';

  const FALLBACK = { lat: 13.0734, lon: -59.584, label: 'Worthing, Christ Church' };

  let stops = $state([]);
  let origin = $state(FALLBACK);
  let nearby = $state([]);
  let from = $state(null);
  let to = $state(null);
  let query = $state('');
  let startQuery = $state('');
  let browsingStart = $state(false);
  let editingDestination = $state(true);
  let journey = $state(null);
  let options = $state([]);
  let error = $state(null);
  let busy = $state(false);
  let mapFailed = $state(false);
  let locating = $state(false);
  let locationFailed = $state(false);
  let sheetHeight = $state(0);
  let sheetWidth = $state(0);
  let windowWidth = $state(0);
  let placeRows = $state([]);
  let placeBusy = $state(false);

  const placeCache = new Map();
  let searchToken = 0;

  let startMatches = $derived(
    startQuery.trim()
      ? stops
          .filter((stop) => stop.name.toLowerCase().includes(startQuery.trim().toLowerCase()))
          .slice(0, 8)
      : nearby
  );

  let matches = $derived(
    query.trim()
      ? stops
          .filter((stop) => stop.name.toLowerCase().includes(query.trim().toLowerCase()))
          .slice(0, 8)
      : []
  );

  $effect(() => {
    const text = query.trim();
    if (text.length < 3) {
      placeRows = [];
      return;
    }
    const timer = setTimeout(() => lookupPlaces(text), 350);
    return () => clearTimeout(timer);
  });

  let walks = $derived(journey ? journey.legs.filter((leg) => leg.type === 'walk').length + (from && from.walk_minutes ? 1 : 0) : 0);

  let view = $derived.by(() => {
    const pins = [{ lat: origin.lat, lon: origin.lon, cls: 'me' }];
    const paths = [];
    const points = [{ lat: origin.lat, lon: origin.lon }];
    if (journey) {
      if (from && !from.picked) {
        paths.push({ points: [{ lat: origin.lat, lon: origin.lon }, { lat: from.lat, lon: from.lon }], color: '#9aa5ae', width: 3 });
      }
      let rides = 0;
      for (const leg of journey.legs) {
        const color = leg.type === 'ride' ? LINES[rides++ % LINES.length] : '#8b98a3';
        if (leg.path && leg.path.length > 1) paths.push({ points: leg.path, color, width: leg.type === 'ride' ? 5 : 3 });
        if (leg.type === 'ride' && leg.path.length) {
          const first = leg.path[0];
          const last = leg.path[leg.path.length - 1];
          pins.push({ lat: first.lat, lon: first.lon, cls: 'small' });
          pins.push({ lat: last.lat, lon: last.lon, cls: 'change' });
          points.push({ lat: first.lat, lon: first.lon }, { lat: last.lat, lon: last.lon });
        }
      }
    } else {
      for (const stop of nearby) {
        pins.push({ lat: stop.lat, lon: stop.lon, cls: 'small' });
        points.push({ lat: stop.lat, lon: stop.lon });
      }
      if (from) pins.push({ lat: from.lat, lon: from.lon, cls: 'end' });
      if (to) pins.push({ lat: to.lat, lon: to.lon, cls: 'end', label: to.name });
    }
    return {
      pins,
      paths,
      padding:
        sheetWidth < windowWidth
          ? { top: 16, right: 16, bottom: 16, left: sheetWidth + 16 }
          : { top: 64, right: 16, bottom: sheetHeight + 16, left: 16 },
      center: fit(points)
    };
  });

  onMount(async () => {
    try {
      const response = await fetch('/api/stops');
      if (response.ok) stops = (await response.json()).stops;
    } catch (cause) {
      stops = [];
    }
    await loadNear(origin);
    const params = new URLSearchParams(location.search);
    const start = stops.find((candidate) => candidate.id === Number(params.get('from')));
    if (start) chooseStart(start);
    const wanted = Number(params.get('to'));
    if (wanted) {
      const stop = stops.find((candidate) => candidate.id === wanted);
      if (stop) chooseDestination(stop);
    }
  });

  async function loadNear(target) {
    const response = await fetch(`/api/nearby?at=${target.lat},${target.lon}&limit=3`);
    const body = await response.json();
    nearby = body.stops;
    for (const stop of nearby) {
      stop.walk_minutes = Math.max(1, Math.round(stop.metres / 1000 / 4.8 * 60));
    }
    if (!from || !nearby.some((stop) => stop.id === from.id)) {
      from = nearby[0];
    }
  }

  function useMyLocation() {
    locationFailed = !navigator.geolocation;
    if (locationFailed) return;
    locating = true;
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        origin = { lat: position.coords.latitude, lon: position.coords.longitude, label: 'your location' };
        try {
          await loadNear(origin);
        } finally {
          locating = false;
        }
      },
      () => {
        locating = false;
        locationFailed = true;
      },
      { timeout: 8000 }
    );
  }

  // A typed place name is not a stop: ask MapKit where it is, then use the
  // stop you would actually walk to from there.
  async function lookupPlaces(text) {
    if (typeof window === 'undefined' || !window.mapkit || placeCache.has(text)) {
      if (placeCache.has(text)) placeRows = placeCache.get(text);
      return;
    }
    const token = ++searchToken;
    placeBusy = true;
    try {
      const region = new window.mapkit.CoordinateRegion(
        new window.mapkit.Coordinate(13.19, -59.54),
        new window.mapkit.CoordinateSpan(0.4, 0.34)
      );
      const search = new window.mapkit.Search({ region });
      const result = await new Promise((resolve, reject) => {
        search.search(text, (error, value) => (error ? reject(error) : resolve(value)));
      });
      const seen = new Set();
      const rows = [];
      for (const place of (result && result.places) || []) {
        const coordinate = place.coordinate;
        if (!coordinate) continue;
        const { latitude, longitude } = coordinate;
        if (latitude < 13.0 || latitude > 13.36 || longitude < -59.72 || longitude > -59.38) continue;
        const stop = nearestStop(stops, latitude, longitude);
        if (!stop || stop.metres > 1500 || seen.has(stop.id)) continue;
        seen.add(stop.id);
        rows.push({ place: place.name, stop, metres: stop.metres, minutes: stop.minutes });
        if (rows.length >= 4) break;
      }
      placeCache.set(text, rows);
      if (token === searchToken) placeRows = rows;
    } catch (cause) {
      if (token === searchToken) placeRows = [];
    } finally {
      if (token === searchToken) placeBusy = false;
    }
  }

  async function plan() {
    if (!from || !to) return;
    if (from.id === to.id) {
      error = 'same-stop';
      return;
    }
    busy = true;
    error = null;
    journey = null;
    const now = new Date();
    const time = String(now.getHours()).padStart(2, '0') + ':' + String(now.getMinutes()).padStart(2, '0');
    const day = now.getDay() === 0 ? 'sunday' : now.getDay() === 6 ? 'saturday' : 'weekday';
    try {
      const response = await fetch(`/api/plan?from=${from.id}&to=${to.id}&time=${time}&day=${day}`);
      const body = await response.json();
      if (body.error) {
        error = body.error;
      } else if (!body.journey) {
        error = 'no-route';
      } else {
        options = body.options;
        journey = body.journey;
      }
    } catch (cause) {
      error = 'The planner did not answer.';
    } finally {
      busy = false;
    }
  }

  function chooseDestination(stop, place = null) {
    to = { ...stop, place };
    query = '';
    browsingStart = false;
    editingDestination = false;
    plan();
  }

  function chooseStart(stop) {
    // A start picked by name is deliberate: no walk from here is implied.
    const picked = stop.metres === undefined;
    const metres = picked ? null : stop.metres;
    from = {
      ...stop,
      metres,
      picked,
      walk_minutes: picked ? 0 : Math.max(1, Math.round((metres / 1000 / 4.8) * 60))
    };
    browsingStart = false;
    startQuery = '';
    if (to) plan();
  }

  function tapMap(lat, lon) {
    const stop = nearestStop(stops, lat, lon);
    if (stop) chooseDestination(stop);
  }

  function clearDestination() {
    to = null;
    journey = null;
    options = [];
    error = null;
    query = '';
    editingDestination = true;
  }
</script>

<svelte:head>
  <title>Barbados bus routes</title>
  <meta name="description" content="Plan a bus trip anywhere in Barbados from the nearest stop." />
</svelte:head>

<svelte:window bind:innerWidth={windowWidth} />

<div class="app">
  <MapView {view} onTap={tapMap} onError={() => (mapFailed = true)} />

  <div class="chrome">
    <a class="brand" href="/">BBBR <span>bus routes</span></a>
    <div class="chrome-right">
      <a class="pill-btn" href="/routes/">Routes</a>
      <a class="pill-btn" href="/stops/">Stops</a>
      <button class="pill-btn" onclick={useMyLocation} disabled={locating} aria-label="Use my location">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 3 3 10.5v1l6.8 2.7 2.7 6.8h1z" /></svg>
        <span>{locating ? 'Locating…' : 'Use my location'}</span>
      </button>
    </div>
  </div>

  <div class="sheet" bind:clientHeight={sheetHeight} bind:clientWidth={sheetWidth}>
    <div class="sheet-head">
      <div class="tripbox">
        <button class="slot" class:on={browsingStart} onclick={() => (browsingStart = true)}>
          <span class="dot"></span>
          <span style="flex:1">
            <b>{from ? from.name : 'Finding a stop'}</b>
            <small>{from ? (from.picked ? 'starting here' : from.walk_minutes + ' min walk from ' + origin.label) : 'near you'}</small>
          </span>
          <span class="slot-change">change</span>
        </button>
        {#if to && !editingDestination}
          <div class="slot on">
            <button class="slot-main" onclick={() => (editingDestination = true)}>
              <span class="dot end"></span>
              <span>
                <b>{to.name}</b>
                <small>{to.place ? 'nearest stop to ' + to.place : 'destination'}</small>
              </span>
            </button>
            <button class="slot-change" onclick={clearDestination}>clear</button>
          </div>
        {:else}
          <label class="slot" class:on={!browsingStart}>
            <span class="dot end"></span>
            <input bind:value={query} placeholder="Where to?" />
            {#if to}
              <button class="slot-change" onclick={clearDestination}>clear</button>
            {:else}
              <span class="slot-change">on the map</span>
            {/if}
          </label>
        {/if}
      </div>
    </div>

    <div class="sheet-body">
      {#if mapFailed}
        <div class="note"><strong>The map could not load.</strong> The planner still works; pick a stop by name.</div>
      {/if}

      {#if locationFailed}
        <div class="note" role="alert"><strong>Your location is not available.</strong> Allow it in the browser, or tap "change" to pick the stop you are starting from.</div>
      {/if}

      {#if query.trim()}
        {#if matches.length}
          <div class="label">{plural(matches.length, 'stop', 'stops')} <em>tap to plan</em></div>
        {/if}
        {#each matches as stop (stop.id)}
          <button class="row stop" onclick={() => chooseDestination(stop)}>
            <span>
              <span class="name">{stop.name}</span>
              <span class="meta">{stop.parish || 'Barbados'}</span>
            </span>
            <span class="right">{plural(stop.numbers.length, 'route', 'routes')}</span>
          </button>
        {/each}

        {#if placeRows.length}
          <div class="label">Near a place <em>nearest stop to it</em></div>
          {#each placeRows as row (row.stop.id + row.place)}
            <button class="row" onclick={() => chooseDestination(row.stop, row.place)}>
              <span class="walkbadge">{row.minutes}<small>min</small></span>
              <span>
                <span class="name">{row.place}</span>
                <span class="meta">nearest stop · {row.stop.name} · {row.metres} m</span>
              </span>
              <span class="right"></span>
            </button>
          {/each}
        {:else if placeBusy}
          <div role="status">
            <div class="label">Looking for stops near that place</div>
            <div class="skel"></div><div class="skel"></div>
          </div>
        {:else if !matches.length}
          <div class="note"><strong>Nothing found for that.</strong> Try a longer name; place names resolve to the closest stop.</div>
        {/if}
      {:else if browsingStart}
        <div class="label">Start from <em>any stop, or one near {origin.label}</em></div>
        <div class="searchbox" style="margin-bottom:10px">
          <input bind:value={startQuery} placeholder="Search the stop you are starting from" />
        </div>
        {#each startMatches as stop (stop.id)}
          <button class="row" class:on={from && from.id === stop.id} onclick={() => chooseStart(stop)}>
            <span class="walkbadge">{stop.walk_minutes ?? Math.max(1, Math.round((haversine(origin.lat, origin.lon, stop.lat, stop.lon) / 1000 / 4.8) * 60))}<small>min</small></span>
            <span>
              <span class="name">{stop.name}</span>
              <span class="meta">{stop.metres ? stop.metres + ' m · ' : ''}{plural(stop.numbers.length, 'route', 'routes')}</span>
            </span>
            <span class="right">{from && from.id === stop.id ? 'start' : ''}</span>
          </button>
        {/each}
        <div class="note">Search above for any of the 619 stops, or tap the map to set the destination.</div>
      {:else if busy}
        <div role="status">
          <div class="label">Planning</div>
          <div class="skel"></div><div class="skel"></div><div class="skel"></div>
        </div>
      {:else if error === 'no-route'}
        <div class="empty"><b>No bus route</b>Nothing connects {from.name} and {to.name} at this hour.</div>
        <button class="link" onclick={clearDestination}>Pick another destination</button>
      {:else if error === 'same-stop'}
        <div class="note"><strong>That is where you are starting.</strong> Pick a stop further away.</div>
      {:else if error}
        <div class="empty"><b>Something went wrong</b>{error}</div>
      {:else if journey}
        <div class="journey-total">
          <b>{span(journey.minutes + (from.walk_minutes || 0))}</b>
          <span>door to door · {plural(journey.rides, 'ride', 'rides')} · {plural(walks, 'walk', 'walks')}</span>
        </div>
        {#if from.walk_minutes}
          <div class="leg">
            <span class="bar walk"></span>
            <div>
              <div class="leg-top"><b>Walk {from.walk_minutes} min</b><span>{from.metres} m</span></div>
              <div class="leg-main">To {from.name}</div>
            </div>
          </div>
        {/if}
        {#each journey.legs as leg, index (index)}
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
              <span class="bar" style="--c:{LINES[journey.legs.slice(0, index).filter((before) => before.type === 'ride').length % LINES.length]}"></span>
              <div>
                <div class="leg-top"><b>{leg.route_number}</b><span>{every(leg.headway)}</span></div>
                <div class="leg-main">{leg.from} → <b>{leg.to}</b></div>
                <div class="leg-when">{leg.depart} → {leg.arrive} · {leg.minutes} min ride</div>
                <a class="link" href={"/route/" + encodeURIComponent(leg.route_id) + "/"}>See the whole route</a>
              </div>
            </div>
          {/if}
        {/each}
        {#if journey.rides > 1}
          <div class="change"><i></i>Change at {journey.legs.find((leg) => leg.type === 'ride').to}</div>
        {/if}
      {:else}
        <div class="label">Closest stops <em>tap one to start there</em></div>
        {#each nearby as stop (stop.id)}
          <button class="row" class:on={from && from.id === stop.id} onclick={() => chooseStart(stop)}>
            <span class="walkbadge">{stop.walk_minutes}<small>min</small></span>
            <span>
              <span class="name">{stop.name}</span>
              <span class="meta">{stop.metres} m · {plural(stop.numbers.length, 'route', 'routes')}</span>
            </span>
            <span class="right">{from && from.id === stop.id ? 'start' : ''}</span>
          </button>
        {/each}
        <div class="note">Tap the map or type a stop to pick a destination. Every route serves its own stops, so you can target any of the 619 in Barbados.</div>
      {/if}
    </div>
  </div>
</div>
