<script>
  import { shell } from '$lib/shell.svelte.js';

  // Goes back when the visitor came from inside the app, and up to the index when they landed here.
  let { href, label } = $props();

  function back(event) {
    if (!shell.navigated) return;
    event.preventDefault();
    history.back();
  }
</script>

<a class="link" {href} onclick={back}>‹ {shell.navigated ? 'Back' : label}</a>
