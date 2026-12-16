<script>
  import { shell } from '$lib/shell.svelte.js';
  import Back from '$lib/Back.svelte';
  import RouteView from '$lib/RouteView.svelte';

  let { data } = $props();

  $effect(() => {
    shell.surface = 'browse';
  });
</script>

<svelte:head>
  <title>Route {data.route.number} · Barbados bus routes</title>
  <meta name="description" content={data.route.from + ' to ' + data.route.to + ' by bus.'} />
</svelte:head>

<Back href="/?surface=browse" label="Browse" />
<RouteView route={data.route} />
