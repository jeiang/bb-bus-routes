<script>
  import { shell } from './shell.svelte.js';
  import { searchAll, RESULT_LIMIT } from './search.js';
  import Results from './Results.svelte';

  let { placeholder = 'Where to?', label = 'Search', onPick, onLocate = null } = $props();

  let rows = $derived(searchAll(shell.stops, shell.routes, shell.places, shell.query));
  let querying = $derived(shell.query.trim().length > 0);

  const placeCache = new Map();
  let token = 0;

  const REGION = () => ({
    lat: 13.19,
    lon: -59.54,
    span: 0.4,
    lonSpan: 0.34
  });

  // A typed name that is not a stop or a route may still be a place: ask MapKit where it is.
  async function lookupPlaces(value) {
    if (placeCache.has(value)) {
      shell.places = placeCache.get(value);
      return;
    }
    if (!window.mapkit) return;
    const mine = ++token;
    shell.placesBusy = true;
    try {
      const at = REGION();
      const region = new window.mapkit.CoordinateRegion(
        new window.mapkit.Coordinate(at.lat, at.lon),
        new window.mapkit.CoordinateSpan(at.span, at.lonSpan)
      );
      const found = await new Promise((resolve, reject) => {
        new window.mapkit.Search({ region }).search(value, (error, result) =>
          error ? reject(error) : resolve(result)
        );
      });
      const places = [];
      for (const place of (found && found.places) || []) {
        const coordinate = place.coordinate;
        if (!coordinate) continue;
        const { latitude, longitude } = coordinate;
        if (latitude < 13.0 || latitude > 13.36 || longitude < -59.72 || longitude > -59.38) continue;
        places.push({ name: place.name, lat: latitude, lon: longitude });
        if (places.length >= 3) break;
      }
      placeCache.set(value, places);
      if (mine === token) shell.places = places;
    } catch (cause) {
      if (mine === token) shell.places = [];
    } finally {
      if (mine === token) shell.placesBusy = false;
    }
  }

  $effect(() => {
    const value = shell.query.trim();
    shell.places = [];
    if (value.length < 3) return;
    const timer = setTimeout(() => lookupPlaces(value), 350);
    return () => clearTimeout(timer);
  });

  function reset() {
    shell.query = '';
    shell.places = [];
  }
</script>

<div class="searchbox">
  <input
    bind:value={shell.query}
    {placeholder}
    aria-label={label}
    autocomplete="off"
    onkeydown={(event) => event.key === 'Escape' && reset()}
  />
  {#if querying}
    <button class="search-clear" onclick={reset} aria-label="Clear the search">×</button>
  {/if}
  {#if onLocate}
    <button class="search-locate" onclick={onLocate} aria-label="Use my location" title="Use my location">
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
        <circle cx="12" cy="12" r="6" fill="none" stroke="currentColor" stroke-width="2" />
        <path d="M12 2v3M12 19v3M2 12h3M19 12h3" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
      </svg>
    </button>
  {/if}
</div>

{#if querying}
  {#if rows.length}
    <Results {rows} {onPick} />
  {:else if shell.placesBusy}
    <div role="status"><div class="label">Looking for places</div><div class="skel"></div></div>
  {:else if shell.query.trim().length >= 3}
    <p class="hint">Nothing found for that. Try a longer name, a route number, or tap the map.</p>
  {/if}
  {#if rows.length === RESULT_LIMIT}
    <p class="hint">The best {RESULT_LIMIT} matches. Keep typing to narrow them.</p>
  {/if}
{/if}
