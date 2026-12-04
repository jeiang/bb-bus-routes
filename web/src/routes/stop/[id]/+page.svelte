<script>
  import { every, plural } from '$lib/format.js';
  import MapView from '$lib/Map.svelte';
  import Topbar from '$lib/Topbar.svelte';
  import { fit } from '$lib/map.js';

  let { data } = $props();
  let stop = $derived(data.stop);
  let mapFailed = $state(false);

  let view = $derived({
    pins: [{ lat: stop.lat, lon: stop.lon, cls: 'end', label: stop.name }],
    center: fit([stop])
  });
</script>

<svelte:head>
  <title>{stop.name} · Barbados bus routes</title>
  <meta name="description" content={'Bus routes calling at ' + stop.name + ' in ' + (stop.parish || 'Barbados') + '.'} />
</svelte:head>

<div class="page">
  <Topbar />
  <div class="split">
    {#if !mapFailed}
      <div class="sidemap"><MapView {view} onError={() => (mapFailed = true)} /></div>
    {/if}
    <div class="doc">
      <h1>{stop.name}</h1>
      <p class="lede">{stop.parish || 'Barbados'} · {plural(stop.numbers.length, 'route', 'routes')} call here</p>

      <div class="sections">
        <section>
          <h2>Straight from here</h2>
          {#if stop.options.length}
            {#each stop.options as option (option.route_id + ':' + option.end.id)}
              <a class="row" href={"/?to=" + option.end.id}>
                <span class="tag">{option.number}</span>
                <span>
                  <span class="name">{option.end.name}</span>
                  <span class="meta">{option.minutes} min ride</span>
                </span>
                <span class="right"><span class="freq">{every(option.headway)}</span></span>
              </a>
            {/each}
          {:else}
            <p class="lede">This is the last stop on the routes that call here, so nothing leaves it.</p>
          {/if}
        </section>

        {#if stop.numbers.length}
          <section>
            <h2>Routes calling here</h2>
            <ul class="tags">
              {#each stop.numbers as number (number)}
                <li class="tag">{number}</li>
              {/each}
            </ul>
          </section>
        {/if}
      </div>
    </div>
  </div>
</div>
