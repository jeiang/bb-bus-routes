<script>
  import { shell } from '$lib/shell.svelte.js';
  import Back from '$lib/Back.svelte';
  import StopView from '$lib/StopView.svelte';

  let { data } = $props();

  $effect(() => {
    shell.surface = 'browse';
  });
</script>

<svelte:head>
  <title>{data.stop.name} · Barbados bus routes</title>
  <meta name="description" content={'Bus routes calling at ' + data.stop.name + ' in ' + (data.stop.parish || 'Barbados') + '.'} />
</svelte:head>

<Back href="/?surface=browse" label="Browse" />
<StopView stop={data.stop} through={data.through} />
