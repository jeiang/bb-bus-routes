<script>
  import { shell, openStop, openRoute, openArea } from './shell.svelte.js';
  import Search from './Search.svelte';
  import AreaView from './AreaView.svelte';

  function pick(row) {
    if (row.kind === 'stop') openStop(row.stop);
    else if (row.kind === 'route') openRoute(row.route);
    else openArea(row.place);
  }
</script>

<Search label="Search" placeholder="A stop, a bus number or an area" onPick={pick} />

{#if !shell.query}
  {#if shell.browse?.kind === 'area'}
    <AreaView area={shell.browse} />
  {:else}
    <p class="hint">
      Every dot on the map is a stop. Tap one, search for a stop or an area, or search a bus number to
      see where it goes.
    </p>
  {/if}
{/if}
