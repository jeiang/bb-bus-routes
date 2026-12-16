<script>
  import { every, plural } from './format.js';
  import { shell, trip, setEnd, asEnd } from './shell.svelte.js';

  let { stop, through = [], loading = false } = $props();

  const SHOWN = 12;
  let all = $state(false);
  // A terminal carries dozens of directions; the first few are what a reader scans.
  let listed = $derived(
    [...through].sort((a, b) => a.number.localeCompare(b.number, 'en', { numeric: true })).slice(0, all ? through.length : SHOWN)
  );

  $effect(() => {
    shell.view = {
      key: 'stop:' + stop.id,
      lines: [],
      pins: [{ lat: stop.lat, lon: stop.lon, cls: 'end', label: stop.name }],
      focus: stop,
      mark: stop.id
    };
  });

  function use(which) {
    setEnd(which, asEnd(stop));
    shell.surface = 'plan';
  }

  let busy = $derived(Boolean(trip.from && trip.to));
</script>

<h1>{stop.name}</h1>
<p class="lede">{stop.parish || 'Barbados'} · {plural(through.length, 'route', 'routes')} through here</p>

<div class="actions">
  {#if busy}
    <button class="btn" onclick={() => use('from')}>Replace the start</button>
    <button class="btn primary" onclick={() => use('to')}>Replace the destination</button>
  {:else if !trip.from}
    <button class="btn primary" onclick={() => use('from')}>Start here</button>
    <button class="btn" onclick={() => use('to')}>Go here</button>
  {:else}
    <button class="btn" onclick={() => use('from')}>Start here</button>
    <button class="btn primary" onclick={() => use('to')}>Go here</button>
  {/if}
</div>

{#if through.length}
  <div class="label">Routes through here</div>
  {#each listed as route (route.id)}
    <a class="row" href={'/route/' + encodeURIComponent(route.id) + '/'}>
      <span class="tag">{route.number}</span>
      <span>
        <span class="name">{route.from} → {route.to}</span>
        <span class="meta">{every(route.headway)}</span>
      </span>
    </a>
  {/each}
  {#if through.length > SHOWN}
    <button class="link" onclick={() => (all = !all)}>{all ? 'Show fewer' : 'Show all ' + through.length + ' directions'}</button>
  {/if}
{:else if loading}
  <div role="status"><div class="skel"></div><div class="skel"></div></div>
{:else}
  <p class="lede">No bus route stops here.</p>
{/if}
