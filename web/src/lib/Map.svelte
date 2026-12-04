<script>
  import { onMount } from 'svelte';
  import { createMap } from './map.js';

  let { view = null, padding = null, onTap = null, onError = null } = $props();
  let element;
  let instance = $state(null);

  onMount(() => {
    instance = createMap(element, { onTap, onError });
    return () => instance.destroy();
  });

  $effect(() => {
    if (instance) instance.pad(padding);
  });

  $effect(() => {
    if (instance && view) instance.show(view);
  });
</script>

<div class="map" bind:this={element}></div>
