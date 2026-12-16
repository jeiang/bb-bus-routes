<script>
  import { every, span, plural, dayChip } from './format.js';
  import { LINES } from './map.js';
  import { shell, trip, pickOption, badges } from './shell.svelte.js';

  const SHOWN = 6;
  let all = $state(false);
  let legsEl = $state();
  let wanted = $state(false);

  let listed = $derived(all ? trip.options : trip.options.slice(0, SHOWN));
  let option = $derived(trip.options[trip.pick]);

  // Picking an option is a question about that option, so its legs come into view
  // once they arrive — the list of ways is longer than the sheet.
  function pick(index) {
    wanted = true;
    pickOption(index);
  }

  $effect(() => {
    if (!wanted || !option?.legs || !legsEl) return;
    wanted = false;
    requestAnimationFrame(() => legsEl.scrollIntoView({ block: 'nearest' }));
  });

  // Each ride is drawn in a colour; the bar on its row is the same colour on the map.
  const rideIndex = (index) => option.legs.slice(0, index).filter((leg) => leg.type === 'ride').length;

  function openLeg(index) {
    shell.leg = shell.leg === index ? null : index;
  }
</script>

<div class="label">
  {plural(trip.options.length, 'way', 'ways')} <em>to make this trip</em>
</div>

<div class="options">
  {#each listed as candidate, index (index)}
    <button class="option" aria-pressed={trip.pick === index} onclick={() => pick(index)}>
      <b>{plural(candidate.rides, 'bus', 'buses')}</b>
      <span class="meta">{span(candidate.minutes)} · {every(candidate.headway)}</span>
      {#if dayChip(candidate.days)}<span class="days">{dayChip(candidate.days)}</span>{/if}
      <span class="tags">
        {#each candidate.numbers as number, at (at)}<span class="tag">{number}</span>{/each}
        {#each badges(candidate, trip.options) as badge (badge)}<span class="freq">{badge}</span>{/each}
      </span>
      {#if candidate.alight}<span class="option-alight">Get off at {candidate.alight}</span>{/if}
    </button>
  {/each}
</div>

{#if trip.options.length > SHOWN}
  <button class="link" onclick={() => (all = !all)}>
    {all ? 'Show the best ' + SHOWN : 'Show all ' + trip.options.length}
  </button>
{/if}

{#if option?.legs}
  <div class="legs" bind:this={legsEl}>
    {#if option.access}
      <div class="leg">
        <span class="bar walk"></span>
        <div>
          <div class="leg-top"><b>Walk {option.access.minutes} min</b><span>{option.access.metres} m</span></div>
          <div class="leg-main">To {option.access.stop.name}</div>
        </div>
      </div>
    {/if}
    {#each option.legs as leg, index (index)}
      {#if leg.type === 'walk'}
        <div class="leg">
          <span class="bar walk"></span>
          <div>
            <div class="leg-top"><b>Walk {leg.minutes} min</b><span>{leg.metres} m</span></div>
            <div class="leg-main">{leg.from} → {leg.to}</div>
          </div>
        </div>
      {:else}
        <div class="leg" class:on={shell.leg === index}>
          <span class="bar" style="--c:{LINES[rideIndex(index) % LINES.length]}"></span>
          <div>
            <button class="leg-head" aria-expanded={shell.leg === index} onclick={() => openLeg(index)}>
              <span class="leg-top"><b>{leg.route_number}</b><span>{every(leg.headway)}</span></span>
              <span class="leg-main">{leg.from} → <b>{leg.to}</b></span>
              <span class="leg-when">
                {plural(leg.between.length, 'stop', 'stops')}
                {shell.leg === index ? '· tap to close' : '· tap to see them'}
              </span>
            </button>
            {#if shell.leg === index}
              <ol class="between">
                {#each leg.between as stop, at (stop.id + ':' + at)}
                  <li class:board={at === 0} class:alight={at === leg.between.length - 1}>{stop.name}</li>
                {/each}
              </ol>
            {/if}
            <a class="link" href={'/route/' + encodeURIComponent(leg.route_id) + '/'}>See the whole route</a>
          </div>
        </div>
      {/if}
    {/each}
    {#if option.egress}
      <div class="leg">
        <span class="bar walk"></span>
        <div>
          <div class="leg-top"><b>Walk {option.egress.minutes} min</b><span>{option.egress.metres} m</span></div>
          <div class="leg-main">{option.egress.stop.name} → {trip.to.name}</div>
        </div>
      </div>
    {/if}
  </div>
{:else if trip.options.length}
  <div role="status"><div class="skel"></div><div class="skel"></div></div>
{/if}
