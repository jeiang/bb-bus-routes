<script>
  import { page } from '$app/state';

  const links = [
    ['/routes/', 'Routes'],
    ['/stops/', 'Stops']
  ];
</script>

<header class="topbar">
  <a href="/">BBBR <span>bus routes</span></a>
  <nav class="topbar-nav">
    {#each links as [href, label] (href)}
      <a {href} aria-current={page.url.pathname === href ? 'page' : undefined}>{label}</a>
    {/each}
  </nav>
</header>
