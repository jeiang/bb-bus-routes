<script>
  import { every, plural, walkMinutes } from './format.js';

  let { rows, onPick } = $props();

  const key = (row) =>
    row.kind + ':' + (row.stop ? row.stop.id : row.route ? row.route.id : row.place.name + row.place.lat);
</script>

<div class="results">
  {#each rows as row (key(row))}
    <button class="row result" onclick={() => onPick(row)}>
      <span class="kind" class:route={row.kind === 'route'} class:area={row.kind === 'area'}>
        {row.kind === 'stop' ? 'stop' : row.kind === 'route' ? 'route' : 'area'}
      </span>
      <span>
        {#if row.kind === 'stop'}
          <span class="name">{row.stop.name}</span>
          <span class="meta">
            {row.stop.parish || 'Barbados'} · {plural(row.stop.numbers.length, 'route', 'routes')}
            {row.stop.metres !== undefined ? ' · ' + walkMinutes(row.stop.metres) + ' min walk' : ''}
          </span>
        {:else if row.kind === 'route'}
          <span class="name"><b>{row.route.number}</b> {row.route.from} → {row.route.to}</span>
          <span class="meta">{every(row.route.headway)} · {plural(row.route.stops, 'stop', 'stops')}</span>
        {:else}
          <span class="name">{row.place.name}</span>
          <span class="meta">Area · stop anywhere in it</span>
        {/if}
      </span>
    </button>
  {/each}
</div>
