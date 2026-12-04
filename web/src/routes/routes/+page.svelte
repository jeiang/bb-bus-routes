<script>
  import { every } from '$lib/format.js';
  import { shell } from '$lib/shell.svelte.js';

  let { data } = $props();
  let needle = $derived(shell.filter.routes.trim().toLowerCase());

  let shown = $derived(
    needle
      ? data.routes.filter(
          (route) =>
            route.number.toLowerCase().includes(needle) ||
            route.from.toLowerCase().includes(needle) ||
            route.to.toLowerCase().includes(needle)
        )
      : data.routes
  );

  $effect(() => {
    shell.view = { key: 'idle' };
  });
</script>

<svelte:head>
  <title>Routes · Barbados bus routes</title>
  <meta name="description" content="Every bus route in Barbados, with where it starts, where it ends and how often it runs." />
</svelte:head>

<h1 class="sr-only">Routes</h1>
<div class="searchbox">
  <input bind:value={shell.filter.routes} placeholder="Filter {data.routes.length} route directions" aria-label="Filter routes" />
</div>

<div class="label">{shown.length} shown</div>
{#each shown as route (route.id)}
  <a class="row" href={'/route/' + encodeURIComponent(route.id) + '/'}>
    <span class="tag">{route.number}</span>
    <span>
      <span class="name">{route.from} → {route.to}</span>
      <span class="meta">{route.stops} stops · {every(route.headway)}{route.duration ? ' · ' + route.duration + ' min' : ''}</span>
    </span>
  </a>
{/each}
