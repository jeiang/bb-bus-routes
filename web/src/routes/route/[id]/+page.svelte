<script>
  import { every, plural } from '$lib/format.js';
  import { LINES, fit } from '$lib/map.js';
  import { shell } from '$lib/shell.svelte.js';
  import Back from '$lib/Back.svelte';

  let { data } = $props();
  let route = $derived(data.route);

  $effect(() => {
    shell.view = {
      key: 'route:' + route.id,
      lines: [{ points: route.path.length ? route.path : route.stops, color: LINES[0], width: 5 }],
      pins: route.stops.map((stop, index) => {
        const terminal = index === 0 || index === route.stops.length - 1;
        return { lat: stop.lat, lon: stop.lon, cls: terminal ? '' : 'dot', label: terminal ? stop.name : null };
      }),
      fit: fit(route.stops)
    };
  });
</script>

<svelte:head>
  <title>Route {route.number} · Barbados bus routes</title>
  <meta name="description" content={route.from + ' to ' + route.to + ' by bus, ' + every(route.headway) + '.'} />
</svelte:head>

<Back href="/routes/" label="Routes" />
<div class="route-head">
  <span class="badge">{route.number}</span>
  <div>
    <h1>{route.from} → {route.to}</h1>
    <p class="lede">
      {plural(route.stops.length, 'stop', 'stops')} · {every(route.headway)}
      {#if route.duration}· {route.duration} min end to end{/if}
    </p>
  </div>
</div>

{#if !route.covers_to}
  <div class="note">
    <strong>The published stop list stops short of {route.to}.</strong>
    The last stop we can place on this route is {route.stops[route.stops.length - 1].name}.
  </div>
{/if}
{#if route.path_derived}
  <div class="note">
    <strong>This line is drawn from the stops, not from the source's own shape.</strong>
    The published line for this route is too coarse to follow the road, so it is routed through its stops instead.
  </div>
{/if}

<div class="label">Stops <em>minutes from the start</em></div>
<ol class="stoplist">
  {#each route.stops as stop, index (stop.id + ':' + index)}
    <li class:term={index === 0 || index === route.stops.length - 1}>
      <i>{index + 1}</i>
      <a href={'/stop/' + stop.id + '/'}>{stop.name}</a>
      <em>{index ? '+' + stop.offset + ' min' : 'start'}</em>
    </li>
  {/each}
</ol>
