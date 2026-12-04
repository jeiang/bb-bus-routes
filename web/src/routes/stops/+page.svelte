<script>
  import { plural } from '$lib/format.js';
  import { shell } from '$lib/shell.svelte.js';

  let { data } = $props();
  let needle = $derived(shell.filter.stops.trim().toLowerCase());

  let shown = $derived(
    needle
      ? data.stops.filter(
          (stop) =>
            stop.name.toLowerCase().includes(needle) ||
            (stop.parish || '').toLowerCase().includes(needle) ||
            stop.numbers.some((number) => number.toLowerCase() === needle)
        )
      : data.stops
  );

  $effect(() => {
    shell.view = { key: 'idle' };
  });
</script>

<svelte:head>
  <title>Stops · Barbados bus routes</title>
  <meta name="description" content="Every bus stop in Barbados, with the routes that call there." />
</svelte:head>

<h1 class="sr-only">Stops</h1>
<div class="searchbox">
  <input bind:value={shell.filter.stops} placeholder="Filter {data.stops.length} stops by name, parish or route" aria-label="Filter stops" />
</div>

<div class="label">{shown.length} shown <em>or tap a dot on the map</em></div>
{#each shown as stop (stop.id)}
  <a class="row stop" href={'/stop/' + stop.id + '/'}>
    <span>
      <span class="name">{stop.name}</span>
      <span class="meta">{stop.parish || 'Barbados'} · {stop.numbers.join(' · ')}</span>
    </span>
    <span class="right">{plural(stop.numbers.length, 'route', 'routes')}</span>
  </a>
{/each}
