<script>
  import { goto } from '$app/navigation';
  import { every, plural } from '$lib/format.js';
  import { LINES } from '$lib/map.js';
  import { shell, setEnd, asEnd } from '$lib/shell.svelte.js';
  import Back from '$lib/Back.svelte';

  let { data } = $props();
  let stop = $derived(data.stop);
  let through = $derived(data.through);

  $effect(() => {
    shell.view = {
      key: 'stop:' + stop.id,
      lines: through.map((route, index) => ({ id: route.id, points: route.path, color: LINES[index % LINES.length], width: 3, opacity: 0.75 })),
      pins: [{ lat: stop.lat, lon: stop.lon, cls: 'end', label: stop.name }],
      focus: stop,
      mark: stop.id
    };
    return () => (shell.hover = null);
  });

  function use(which) {
    setEnd(which, asEnd(stop));
    goto('/');
  }
</script>

<svelte:head>
  <title>{stop.name} · Barbados bus routes</title>
  <meta name="description" content={'Bus routes calling at ' + stop.name + ' in ' + (stop.parish || 'Barbados') + '.'} />
</svelte:head>

<Back href="/stops/" label="Stops" />
<h1>{stop.name}</h1>
<p class="lede">{stop.parish || 'Barbados'} · {plural(through.length, 'route', 'routes')} through here</p>

<div class="actions">
  <button class="btn" onclick={() => use('from')}>From here</button>
  <button class="btn primary" onclick={() => use('to')}>To here</button>
</div>

{#if through.length}
  <div class="label">Routes through here <em>tap a row or a line</em></div>
  {#each through as route, index (route.id)}
    <a
      class="row"
      href={'/route/' + encodeURIComponent(route.id) + '/'}
      onmouseenter={() => (shell.hover = route.id)}
      onmouseleave={() => (shell.hover = null)}
    >
      <span class="tag" style="box-shadow: inset 4px 0 0 {LINES[index % LINES.length]}">{route.number}</span>
      <span>
        <span class="name">{route.from} → {route.to}</span>
        <span class="meta">{every(route.headway)}</span>
      </span>
    </a>
  {/each}
{:else}
  <p class="lede">No route in the dataset calls here.</p>
{/if}
