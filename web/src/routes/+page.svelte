<script>
  import { onMount } from 'svelte';
  import { replaceState } from '$app/navigation';
  import { page } from '$app/state';
  import { shell, trip, loadAll, endParam, endFromParam, plan, areaFor } from '$lib/shell.svelte.js';
  import Plan from '$lib/Plan.svelte';
  import Browse from '$lib/Browse.svelte';

  let ready = $state(false);

  onMount(async () => {
    await loadAll();
    const params = new URLSearchParams(location.search);
    if (params.get('surface') === 'browse') shell.surface = 'browse';
    const area = params.get('area');
    if (area && area.includes(',')) {
      const [lat, lon] = area.split(',').map(Number);
      if (Number.isFinite(lat) && Number.isFinite(lon)) {
        const place = { name: params.get('name') || 'Area on the map', lat, lon };
        shell.browse = { kind: 'area', place, stops: areaFor(place) };
      }
    }
    if (params.has('from') || params.has('to')) {
      trip.from = endFromParam(params.get('from'), shell.stops) || trip.from;
      trip.to = endFromParam(params.get('to'), shell.stops) || trip.to;
      if (trip.from?.area && params.get('from_name')) trip.from.name = params.get('from_name');
      if (trip.to?.area && params.get('to_name')) trip.to.name = params.get('to_name');
      shell.picking = trip.from && trip.to ? null : trip.from ? 'to' : 'from';
      plan(0);
    }
    ready = true;
  });

  // The address bar always names the trip on screen, so it can be shared or reloaded.
  $effect(() => {
    if (!ready) return;
    const params = new URLSearchParams();
    if (trip.from) params.set('from', endParam(trip.from));
    if (trip.to) params.set('to', endParam(trip.to));
    if (trip.from?.area) params.set('from_name', trip.from.name);
    if (trip.to?.area) params.set('to_name', trip.to.name);
    if (shell.surface === 'browse') params.set('surface', 'browse');
    if (shell.surface === 'browse' && shell.browse?.kind === 'area') {
      params.set('area', shell.browse.place.lat.toFixed(5) + ',' + shell.browse.place.lon.toFixed(5));
      params.set('name', shell.browse.place.name);
    }
    const search = params.toString();
    replaceState(search ? '?' + search : '/', {});
  });
</script>

<svelte:head>
  <title>Barbados bus routes</title>
  <meta name="description" content="Plan a bus trip between any two places in Barbados, and see every stop and route on the map." />
</svelte:head>

<h1 class="sr-only">Barbados bus routes</h1>

{#if shell.surface === 'plan'}
  <Plan />
{:else}
  <Browse />
{/if}
