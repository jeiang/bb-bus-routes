<script>
  import { every, plural } from './format.js';
  import { fit, LINES } from './map.js';
  import { shell, setEnd, openStop } from './shell.svelte.js';

  let { route } = $props();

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

  function use(which, stop) {
    setEnd(which, { id: stop.id, name: stop.name, lat: stop.lat, lon: stop.lon });
    shell.surface = 'plan';
  }
</script>

<div class="route-head">
  <span class="badge">{route.number}</span>
  <div>
    <h1>{route.from} → {route.to}</h1>
    <p class="lede">
      {plural(route.stops.length, 'stop', 'stops')} · {every(route.headway)}{route.duration ? ' · ' + route.duration + ' min end to end' : ''}
    </p>
  </div>
</div>

{#if !route.covers_to}
  <div class="note">
    <strong>This route's stop list ends before {route.to}.</strong>
    The last stop we can place on this route is {route.stops[route.stops.length - 1].name}.
  </div>
{/if}
{#if route.path_derived}
  <div class="note">
    <strong>This line joins the stops, not the road.</strong>
    The road-level shape was too coarse to follow.
  </div>
{/if}

<div class="label">Stops <em>first to last</em></div>
<ol class="stoplist">
  {#each route.stops as stop, index (stop.id + ':' + index)}
    <li class:term={index === 0 || index === route.stops.length - 1}>
      <i>{index + 1}</i>
      <button class="stoplink" onclick={() => openStop(stop)}>{stop.name}</button>
      <span class="stop-actions">
        <button class="link" onclick={() => use('from', stop)}>from</button>
        <button class="link" onclick={() => use('to', stop)}>to</button>
      </span>
    </li>
  {/each}
</ol>
