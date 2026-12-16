<script>
  import { plural } from './format.js';
  import { fit } from './map.js';
  import { shell, setEnd, endForArea, openStop } from './shell.svelte.js';

  let { area } = $props();

  $effect(() => {
    shell.view = {
      key: 'area:' + area.place.name + ':' + area.place.lat + ',' + area.place.lon,
      lines: [],
      pins: [{ lat: area.place.lat, lon: area.place.lon, cls: 'change', label: area.place.name }],
      fit: area.stops.length ? fit(area.stops) : null,
      focus: area.place
    };
  });

  function aim(which) {
    setEnd(which, endForArea(area));
    shell.surface = 'plan';
  }
</script>

<h1>{area.place.name}</h1>
<p class="lede">{plural(area.stops.length, 'stop', 'stops')} within walking distance of it</p>

<div class="actions">
  <button class="btn" onclick={() => aim('from')}>Start anywhere here</button>
  <button class="btn primary" onclick={() => aim('to')}>Go anywhere here</button>
</div>

<div class="label">Stops <em>nearest first</em></div>
{#each area.stops as stop (stop.id)}
  <button class="row stop" onclick={() => openStop(stop)}>
    <span>
      <span class="name">{stop.name}</span>
      <span class="meta">{stop.parish || 'Barbados'} · {stop.numbers.join(' · ')}</span>
    </span>
    <span class="right">{stop.metres} m</span>
  </button>
{:else}
  <p class="hint">No stop is within walking distance of this place.</p>
{/each}
