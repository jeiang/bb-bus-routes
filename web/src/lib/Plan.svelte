<script>
  import { onMount } from 'svelte';
  import { haversine } from './format.js';
  import { LINES, fit } from './map.js';
  import { shell, trip, loadAll, setEnd, swap, clear, asEnd, endForArea, openRoute } from './shell.svelte.js';
  import Search from './Search.svelte';
  import Results from './Results.svelte';
  import Trip from './Trip.svelte';

  const WALK = '#8b98a3';

  let nearby = $state([]);
  let locating = $state(false);
  let locationFailed = $state(false);

  onMount(async () => {
    await loadAll();
    if (trip.from || trip.to) return;
    // Only a browser that has already agreed to share a location gets asked for it.
    const asked = await navigator.permissions?.query({ name: 'geolocation' }).catch(() => null);
    if (asked?.state === 'granted') locate({ quiet: true });
  });

  function locate({ quiet = false } = {}) {
    if (!navigator.geolocation) {
      locationFailed = !quiet;
      return;
    }
    locating = true;
    navigator.geolocation.getCurrentPosition(
      (position) => {
        locating = false;
        const { latitude, longitude } = position.coords;
        nearby = shell.stops
          .map((stop) => ({ ...stop, metres: Math.round(haversine(latitude, longitude, stop.lat, stop.lon)) }))
          .sort((a, b) => a.metres - b.metres)
          .slice(0, 8)
          .map((stop) => ({ kind: 'stop', stop }));
      },
      () => {
        locating = false;
        locationFailed = !quiet;
      },
      { timeout: 8000 }
    );
  }

  function edit(which) {
    shell.picking = which;
    shell.query = '';
    shell.places = [];
    shell.leg = null;
  }

  function pick(row, which) {
    if (row.kind === 'route') {
      openRoute(row.route);
      shell.surface = 'browse';
      return;
    }
    const end = row.kind === 'area' ? endForArea({ place: row.place }) : asEnd(row.stop);
    setEnd(which ?? shell.picking, end);
  }

  function dropPin(which) {
    setEnd(which, { name: 'Point on the map', lat: shell.pin.lat, lon: shell.pin.lon });
  }

  let option = $derived(trip.options[trip.pick]);

  // The map draws the open option, or the leg the reader has opened inside it.
  $effect(() => {
    const pins = [];
    const lines = [];
    let points = [];
    let stops = [];
    let openLeg = shell.leg !== null && option?.legs ? option.legs[shell.leg] : null;

    if (option?.legs) {
      let rides = 0;
      if (option.access) lines.push({ points: [trip.from, option.access.stop], color: WALK, width: 3 });
      for (const leg of option.legs) {
        const ride = leg.type === 'ride';
        lines.push({
          id: ride ? leg.route_id : null,
          points: leg.path,
          color: ride ? LINES[rides++ % LINES.length] : WALK,
          width: ride ? 5 : 3
        });
        if (ride) stops = stops.concat((leg.between || []).map((stop) => stop.id));
      }
      if (option.egress) lines.push({ points: [option.egress.stop, trip.to], color: WALK, width: 3 });
      points.push(trip.from);
      for (const line of lines) points = points.concat(line.points);
    }
    if (trip.from) pins.push({ lat: trip.from.lat, lon: trip.from.lon, cls: 'me' });
    if (trip.to) pins.push({ lat: trip.to.lat, lon: trip.to.lon, cls: 'end', label: trip.to.name });
    if (shell.pin) pins.push({ lat: shell.pin.lat, lon: shell.pin.lon, cls: 'change', label: 'Dropped pin' });

    if (openLeg) {
      pins.push({ lat: openLeg.path[0].lat, lon: openLeg.path[0].lon, cls: 'small', label: openLeg.from });
      const last = openLeg.path[openLeg.path.length - 1];
      pins.push({ lat: last.lat, lon: last.lon, cls: 'small', label: openLeg.to });
      shell.view = {
        key: 'leg:' + shell.leg + ':' + trip.pick,
        lines,
        pins,
        stops,
        fit: fit(openLeg.path)
      };
      return;
    }

    shell.view = {
      key: option?.legs ? ['trip', trip.pick, trip.options.length].join(':') : 'plan:idle',
      lines,
      pins,
      stops: option?.legs ? stops : null,
      fit: points.length > 1 ? fit(points) : null
    };
  });
</script>

{#if !trip.from && !trip.to}
  <Search label="Start" placeholder="Where to?" onPick={(row) => pick(row, 'from')} />
  {#if shell.query}
    <!-- the results are the answer -->
  {:else if nearby.length}
    <div class="label">Near you <em>nearest stops first</em></div>
    <Results rows={nearby} onPick={(row) => pick(row, 'from')} />
  {:else}
    <p class="hint">
      Search a stop, a place or a bus number — or tap anywhere on the map.
      <button class="link" onclick={() => locate()}>Use my location</button>
    </p>
  {/if}
{:else}
  {#if shell.picking === 'from'}
    <Search label="Start" placeholder="Where from?" onPick={(row) => pick(row, 'from')} />
  {:else if trip.from}
    <div class="slot">
      <span class="dot"></span>
      <button class="slot-main" onclick={() => edit('from')} aria-label="Change the start, now {trip.from.name}">
        <span>
          <b>{trip.from.name}</b>
          <small>start{trip.from.id ? '' : trip.from.area ? ' · any stop in the area' : ' · walking to the stops nearby'}</small>
        </span>
      </button>
      <button class="slot-change" onclick={() => edit('from')}>change</button>
    </div>
  {:else}
    <button class="slot empty-slot" onclick={() => edit('from')}>Where from?</button>
  {/if}

  {#if shell.picking === 'to'}
    <Search label="Destination" placeholder="Where to?" onPick={(row) => pick(row, 'to')} />
  {:else if trip.to}
    <div class="slot">
      <span class="dot end"></span>
      <button class="slot-main" onclick={() => edit('to')} aria-label="Change the destination, now {trip.to.name}">
        <span>
          <b>{trip.to.name}</b>
          <small>destination{trip.to.id ? '' : trip.to.area ? ' · any stop in the area' : ' · walking from the stops nearby'}</small>
        </span>
      </button>
      <button class="slot-change" onclick={() => edit('to')}>change</button>
    </div>
  {:else}
    <button class="slot empty-slot" onclick={() => edit('to')}>Where to?</button>
  {/if}
{/if}

{#if locationFailed}
  <div class="note" role="alert"><strong>Your location is not available.</strong> Allow it in the browser, or pick the start by name or on the map.</div>
{/if}

{#if shell.pin && !trip.to}
  <div class="card">
    <div class="actions">
      <button class="btn" onclick={() => dropPin('from')}>Start here</button>
      <button class="btn primary" onclick={() => dropPin('to')}>Go here</button>
    </div>
    <button class="link" onclick={() => (shell.pin = null)}>Remove the pin</button>
  </div>
{/if}

{#if trip.from && trip.to}
  <div class="trip-tools">
    <button class="link" onclick={swap}>Swap</button>
    <button class="link" onclick={clear}>Clear</button>
  </div>
{/if}

{#if !shell.query && trip.from && trip.to}
  {#if trip.busy && !trip.options.length}
    <div role="status"><div class="label">Planning</div><div class="skel"></div><div class="skel"></div><div class="skel"></div></div>
  {:else if trip.error === 'none'}
    <div class="empty"><b>No bus journey</b>No bus connects {trip.from.name} and {trip.to.name} on any day. Try a start closer to a main road.</div>
  {:else if trip.error}
    <div class="empty"><b>Something went wrong</b>{trip.error}</div>
  {:else if trip.options.length}
    <Trip />
  {/if}
{/if}
