<script>
  import { every } from '$lib/format.js';
  import Topbar from '$lib/Topbar.svelte';

  let { data } = $props();
  let filter = $state('');

  let shown = $derived(
    filter.trim()
      ? data.routes.filter((route) => {
          const needle = filter.trim().toLowerCase();
          return (
            route.number.toLowerCase().includes(needle) ||
            route.from.toLowerCase().includes(needle) ||
            route.to.toLowerCase().includes(needle)
          );
        })
      : data.routes
  );
</script>

<svelte:head>
  <title>Routes · Barbados bus routes</title>
  <meta name="description" content="Every bus route in Barbados, with where it starts, where it ends and how often it runs." />
</svelte:head>

<div class="page">
  <Topbar />
  <div class="doc wide">
    <h1>Routes</h1>
    <p class="lede">{data.routes.length} route directions</p>

    <div class="searchbox" style="margin:16px 0 6px">
      <input bind:value={filter} placeholder="Filter by number, start or end" />
    </div>

    <div class="label">{shown.length} shown</div>
    <div class="rowgrid">
      {#each shown as route (route.id)}
        <a class="row" href={"/route/" + encodeURIComponent(route.id) + "/"}>
          <span class="tag">{route.number}</span>
          <span>
            <span class="name">{route.from} → {route.to}</span>
            <span class="meta">{route.stops} stops · {every(route.headway)}{route.duration ? ' · ' + route.duration + ' min' : ''}</span>
          </span>
          <span class="right"></span>
        </a>
      {/each}
    </div>
  </div>
</div>
