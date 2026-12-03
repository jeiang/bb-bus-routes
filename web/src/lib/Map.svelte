<script>
  import { onMount } from 'svelte';
  import { createMap } from './map.js';

  let { view = null, onTap = null, onError = null } = $props();
  let element;
  let instance = null;

  onMount(() => {
    instance = createMap(element, { onTap, onError });
    if (view) instance.show(view);
    return () => instance && instance.destroy();
  });

  $effect(() => {
    const next = view;
    if (instance && next) instance.show(next);
  });
</script>

<div class="map" bind:this={element}></div>
