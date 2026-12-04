<script>
  import { plural } from '$lib/format.js';
  import Topbar from '$lib/Topbar.svelte';

  let { data } = $props();
  let filter = $state('');

  let shown = $derived(
    filter.trim()
      ? data.stops.filter((stop) => {
          const needle = filter.trim().toLowerCase();
          return (
            stop.name.toLowerCase().includes(needle) ||
            (stop.parish || '').toLowerCase().includes(needle) ||
            stop.numbers.some((number) => number.toLowerCase() === needle)
          );
        })
      : data.stops
  );
</script>

<svelte:head>
  <title>Stops · Barbados bus routes</title>
  <meta name="description" content="Every bus stop in Barbados, with the routes that call there." />
</svelte:head>

<div class="page">
  <Topbar />
  <div class="doc wide">
    <h1>Stops</h1>
    <p class="lede">{data.stops.length} stops</p>

    <div class="searchbox" style="margin:16px 0 6px">
      <input bind:value={filter} placeholder="Filter by name, parish or route" />
    </div>

    <div class="label">{shown.length} shown</div>
    <div class="rowgrid">
      {#each shown as stop (stop.id)}
        <a class="row stop" href={"/stop/" + stop.id + "/"}>
          <span>
            <span class="name">{stop.name}</span>
            <span class="meta">{stop.parish || 'Barbados'} · {stop.numbers.join(' · ')}</span>
          </span>
          <span class="right">{plural(stop.numbers.length, 'route', 'routes')}</span>
        </a>
      {/each}
    </div>
  </div>
</div>
