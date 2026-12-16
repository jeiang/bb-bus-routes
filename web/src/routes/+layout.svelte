<script>
  import '../app.css';
  import { onMount } from 'svelte';
  import { afterNavigate, goto } from '$app/navigation';
  import { page } from '$app/state';
  import MapView from '$lib/Map.svelte';
  import { shell, trip, loadAll, setEnd, asEnd } from '$lib/shell.svelte.js';

  let { children } = $props();
  let panelHeight = $state(0);
  let panelWidth = $state(0);
  let windowWidth = $state(0);
  let dragHeight = $state(0);

  let padding = $derived(
    panelWidth < windowWidth
      ? { top: 24, right: 24, bottom: 24, left: panelWidth + 24 }
      : { top: 24, right: 24, bottom: panelHeight + 24, left: 24 }
  );

  // Three stops for the phone sheet; the desktop column ignores them.
  const SNAPS = { peek: 112, half: 0.55, full: 0.9 };
  let snapHeight = $derived(
    typeof window !== 'undefined' && SNAPS[shell.snap] < 1
      ? Math.round(window.innerHeight * SNAPS[shell.snap])
      : SNAPS[shell.snap]
  );
  let sheetHeight = $derived(dragHeight ? dragHeight + 'px' : snapHeight + 'px');

  const planning = () => page.url.pathname === '/' && shell.surface === 'plan';

  onMount(loadAll);
  afterNavigate((navigation) => {
    if (navigation.from) shell.navigated = true;
    shell.query = '';
    shell.places = [];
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

  let drag = null;

  function dragStart(event) {
    if (windowWidth >= 900) return;
    drag = { y: event.clientY, height: dragHeight || snapHeight, moved: 0 };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function dragMove(event) {
    if (!drag) return;
    const delta = drag.y - event.clientY;
    drag.moved = Math.max(drag.moved, Math.abs(delta));
    dragHeight = Math.min(Math.max(112, drag.height + delta), Math.round(window.innerHeight * 0.9));
  }

  // A drag settles on the nearest step; a tap on the handle steps to the next one.
  function dragEnd() {
    if (!drag) return;
    const moved = drag.moved > 6;
    const height = dragHeight;
    drag = null;
    dragHeight = 0;
    if (!moved) {
      shell.snap = shell.snap === 'peek' ? 'half' : shell.snap === 'half' ? 'full' : 'peek';
      return;
    }
    const steps = { peek: 112, half: window.innerHeight * 0.55, full: window.innerHeight * 0.9 };
    shell.snap = ['peek', 'half', 'full'].reduce(
      (best, snap) => (Math.abs(steps[snap] - height) < Math.abs(steps[best] - height) ? snap : best),
      'half'
    );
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

  <div class="panel" style="--sheet-h: {sheetHeight}" class:short={shell.snap === 'peek'}>
    <button
      class="grip"
      aria-label="Resize the panel"
      onpointerdown={dragStart}
      onpointermove={dragMove}
      onpointerup={dragEnd}
      onpointercancel={dragEnd}
    ><span></span></button>

    <header class="panel-head">
      <a class="brand" href="/" onclick={() => (shell.surface = 'plan')}>BBBR</a>
      <nav class="seg" aria-label="Surface">
        <button aria-current={shell.surface === 'plan' ? 'page' : undefined} onclick={() => (shell.surface = 'plan')}>Plan</button>
        <button aria-current={shell.surface === 'browse' ? 'page' : undefined} onclick={() => (shell.surface = 'browse')}>Browse</button>
      </nav>
    </header>

    <main class="panel-body" bind:clientHeight={panelHeight} bind:clientWidth={panelWidth}>
      {#if shell.mapFailed}
        <div class="note"><strong>The map could not load.</strong> Everything still works from the lists.</div>
      {/if}
      {@render children()}
    </main>
  </div>
</div>
