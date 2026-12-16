<script>
  import '../app.css';
  import { onMount } from 'svelte';
  import { afterNavigate, goto } from '$app/navigation';
  import { page } from '$app/state';
  import MapView from '$lib/Map.svelte';
  import { shell, trip, loadStops, setEnd, asEnd } from '$lib/shell.svelte.js';

  let { children } = $props();
  let panelHeight = $state(0);
  let panelWidth = $state(0);
  let windowWidth = $state(0);

  let padding = $derived(
    panelWidth < windowWidth
      ? { top: 24, right: 24, bottom: 24, left: panelWidth + 24 }
      : { top: 24, right: 24, bottom: panelHeight + 24, left: 24 }
  );

  const tabs = [
    ['/', 'Plan', (path) => path === '/'],
    ['/stops/', 'Stops', (path) => path.startsWith('/stop')],
    ['/routes/', 'Routes', (path) => path.startsWith('/route')]
  ];

  const planning = () => page.url.pathname === '/';

  onMount(loadStops);
  afterNavigate((navigation) => {
    if (navigation.from) shell.navigated = true;
  });

  // A dot fills whichever end of the trip is still empty; otherwise it is a stop to read.
  function tapStop(stop) {
    if (planning() && shell.picking) setEnd(shell.picking, asEnd(stop));
    else if (planning() && !trip.from) setEnd('from', asEnd(stop));
    else if (planning() && !trip.to) setEnd('to', asEnd(stop));
    else goto('/stop/' + stop.id + '/');
  }

  function tapMap(lat, lon) {
    if (planning() && shell.picking) {
      setEnd(shell.picking, { name: 'Point on the map', lat, lon });
      return;
    }
    shell.pin = { lat, lon };
  }
</script>

<svelte:window bind:innerWidth={windowWidth} />

<div class="app" class:picking={shell.picking}>
  <MapView
    view={shell.view}
    {padding}
    stops={shell.stops}
    hover={shell.hover}
    onTap={tapMap}
    onStop={tapStop}
    onLine={(id) => goto('/route/' + encodeURIComponent(id) + '/')}
    onError={() => (shell.mapFailed = true)}
  />

  <div class="panel" bind:clientHeight={panelHeight} bind:clientWidth={panelWidth}>
    <header class="panel-head">
      <a class="brand" href="/">BBBR</a>
      <nav class="seg">
        {#each tabs as [href, label, active] (href)}
          <a {href} aria-current={active(page.url.pathname) ? 'page' : undefined}>{label}</a>
        {/each}
      </nav>
    </header>
    <main class="panel-body">
      {#if shell.mapFailed}
        <div class="note"><strong>The map could not load.</strong> Everything still works from the lists.</div>
      {/if}
      {@render children()}
    </main>
  </div>
</div>
