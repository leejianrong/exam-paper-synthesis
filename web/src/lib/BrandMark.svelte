<script lang="ts">
  // The Examsmith mark, "Paper Anvil" (docs/brand/): a ticked paper on an anvil, on the verify
  // green tile. Decorative: the product name always sits beside it.
  let { size = 18 }: { size?: number } = $props()
</script>

<svg class="brand-mark" viewBox="0 0 16 16" width={size} height={size} aria-hidden="true" focusable="false">
  <rect width="16" height="16" rx="3.5" />
  <path
    fill-rule="evenodd"
    d="M5 2.15 H9.65 V4.05 Q9.65 4.35 9.95 4.35 H11.75 V7.75 H5 Q4.65 7.75 4.65 7.4 V2.5 Q4.65 2.15 5 2.15 Z M5.9 5.5 L6.65 4.75 L7.5 5.6 L9.2 3.9 L9.95 4.65 L7.5 7.1 Z"
  />
  <path
    d="M10.25 2.3 L11.6 3.75 H10.25 Z M2.45 8.35 H13.55 V8.65 C13.55 9.6 12.25 10.35 10.45 10.85 C9.6 11.1 9.35 11.6 9.55 12.1 C9.75 12.6 10.45 12.75 10.95 13.1 Q11.15 13.25 11.15 13.55 V14 H4.85 V13.55 Q4.85 13.25 5.05 13.1 C5.55 12.75 6.25 12.6 6.45 12.1 C6.65 11.6 6.4 11.1 5.55 10.85 C3.75 10.35 2.45 9.6 2.45 8.65 Z"
  />
</svg>

<style>
  .brand-mark {
    flex: none;
    display: block;
  }
  rect {
    fill: var(--verify);
  }
  path {
    fill: var(--on-accent);
  }
</style>
