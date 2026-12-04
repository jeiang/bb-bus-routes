<script>
  import { onMount } from 'svelte';
  import { createMap } from './map.js';

  let { view = null, padding = null, stops = [], hover = null, onTap = null, onStop = null, onLine = null, onError = null } = $props();
  let element;
  let instance = $state(null);

  onMount(() => {
    instance = createMap(element, { onTap, onStop, onLine });
    if (!instance) {
      if (onError) onError();
      return;
    }
    return () => instance.destroy();
  });

  $effect(() => {
    if (instance) instance.pad(padding);
  });

  $effect(() => {
    if (instance) instance.stops(stops);
  });

  $effect(() => {
    if (instance && view) instance.show(view);
  });

  $effect(() => {
    if (instance) instance.hover(hover);
  });
</script>

<div class="map" bind:this={element}></div>
