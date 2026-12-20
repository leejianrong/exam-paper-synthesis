<script lang="ts" module>
  import { renderDiagramSvg } from './api'
  import type { DiagramSpec } from './diagram'

  // One fetch per distinct spec for the life of the page; a failure is never cached.
  const cache: Record<string, Promise<string>> = {}

  function load(spec: DiagramSpec, option: boolean): Promise<string> {
    const key = (option ? 'option:' : '') + JSON.stringify(spec)
    if (!(key in cache)) {
      cache[key] = renderDiagramSvg(spec, option)
      cache[key].catch(() => delete cache[key])
    }
    return cache[key]
  }
</script>

<script lang="ts">
  // A figure the engine draws (every type but raster): fetch the SVG from POST /render/diagram.
  export let spec: DiagramSpec
  /** One of an MCQ's picture options: the engine may draw a chart small (EXA-199). */
  export let option = false
</script>

{#await load(spec, option)}
  <p class="note" aria-busy="true">Drawing figure…</p>
{:then svg}
  <!-- svg is the engine's own deterministic render of a schema-validated spec. -->
  <!-- eslint-disable-next-line svelte/no-at-html-tags -->
  {@html svg}
{:catch}
  <p class="note" role="alert">The figure could not be drawn.</p>
{/await}

<style>
  .note {
    margin: 0;
    font-size: 0.85rem;
    color: var(--muted, #66708a);
  }
</style>
