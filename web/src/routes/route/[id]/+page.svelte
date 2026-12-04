<script>
  import { every, plural } from '$lib/format.js';
  import MapView from '$lib/Map.svelte';
  import Topbar from '$lib/Topbar.svelte';
  import { LINES, fit } from '$lib/map.js';

  let { data } = $props();
  let route = $derived(data.route);
  let mapFailed = $state(false);

  let view = $derived({
    paths: [{ points: route.stops, color: LINES[0], width: 5 }],
    pins: route.stops.map((stop, index) => {
      const terminal = index === 0 || index === route.stops.length - 1;
      return { lat: stop.lat, lon: stop.lon, cls: terminal ? '' : 'small', label: terminal ? stop.name : null };
    }),
    padding: { top: 32, right: 32, bottom: 32, left: 32 },
    center: fit(route.stops)
  });
</script>

<svelte:head>
  <title>Route {route.number} · Barbados bus routes</title>
  <meta name="description" content={route.from + ' to ' + route.to + ' by bus, ' + every(route.headway) + '.'} />
</svelte:head>

<div class="page">
  <Topbar />
  <div class="split">
    {#if !mapFailed}
      <div class="sidemap"><MapView {view} onError={() => (mapFailed = true)} /></div>
    {/if}
    <div class="doc">
      <div class="badge">{route.number}</div>
      <h1>{route.from} → {route.to}</h1>
      <p class="lede">
        {plural(route.stops.length, 'stop', 'stops')} · {every(route.headway)}
        {#if route.duration}· {route.duration} min end to end{/if}
      </p>

      {#if !route.covers_to}
        <div class="note">
          <strong>The published stop list stops short of {route.to}.</strong>
          The last stop we can place on this route is {route.stops[route.stops.length - 1].name}.
        </div>
      {/if}

      <div class="sections">
        <section>
          <h2>Stops</h2>
          <ol class="stoplist">
            {#each route.stops as stop, index (stop.id + ':' + index)}
              <li class:term={index === 0 || index === route.stops.length - 1}>
                <i>{index + 1}</i>
                <a href={"/stop/" + stop.id + "/"}>{stop.name}</a>
                <em>{index ? '+' + stop.offset + ' min' : 'start'}</em>
              </li>
            {/each}
          </ol>
        </section>

        <section>
          <h2>Plan a trip</h2>
          <p class="lede">
            <a class="link" href={"/?from=" + route.stops[0].id}>Start from {route.stops[0].name}</a> ·
            <a class="link" href={"/?to=" + route.stops[route.stops.length - 1].id}>End at {route.stops[route.stops.length - 1].name}</a>
          </p>
        </section>
      </div>
    </div>
  </div>
</div>
