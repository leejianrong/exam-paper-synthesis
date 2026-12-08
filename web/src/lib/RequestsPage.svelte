<script lang="ts">
  // The front page's access requests (#/requests), for the site's owners only: who asked, as
  // what, when first and last, how many times; Delete once someone is let in or turned down.
  import { onMount } from 'svelte'
  import { deleteAccessRequest, listAccessRequests, type AccessRequest } from './accessRequests'
  import ConfirmDialog from './ConfirmDialog.svelte'
  import { fullDate } from './dates'
  import ErrorNote from './ErrorNote.svelte'
  import { canRetry, errorText } from './errors'

  let rows = $state<AccessRequest[]>([])
  let loaded = $state(false)
  let loadError = $state<unknown>(null)
  let deleting = $state<AccessRequest | null>(null)
  let busy = $state(false)
  let deleteError = $state('')
  let announce = $state('')

  async function load(): Promise<void> {
    loaded = false
    loadError = null
    try {
      rows = await listAccessRequests()
    } catch (e) {
      loadError = e
    } finally {
      loaded = true
    }
  }

  onMount(load)

  function ask(row: AccessRequest): void {
    deleting = row
    deleteError = ''
  }

  async function confirmDelete(): Promise<void> {
    if (!deleting) return
    const row = deleting
    busy = true
    deleteError = ''
    try {
      await deleteAccessRequest(row.id)
      rows = rows.filter((r) => r.id !== row.id)
      announce = `Deleted the request from ${row.email}.`
      deleting = null
    } catch (e) {
      deleteError = errorText(e, "The request wasn't deleted")
    } finally {
      busy = false
    }
  }

  const titleCase = (s: string): string => s.charAt(0).toUpperCase() + s.slice(1)
</script>

<main>
  <h1>Access requests</h1>
  <p class="lede">People who asked for access on the front page, latest first.</p>
  <p class="visually-hidden" role="status">{announce}</p>

  {#if !loaded}
    <p class="muted" role="status">Loading the requests…</p>
  {:else if loadError}
    <ErrorNote message={errorText(loadError, "Couldn't load the access requests")} onRetry={canRetry(loadError) ? load : null} />
  {:else if rows.length === 0}
    <p class="muted">No one has asked for access yet.</p>
  {:else}
    <table>
      <thead>
        <tr>
          <th scope="col">Email</th>
          <th scope="col">Role</th>
          <th scope="col">First requested</th>
          <th scope="col">Last requested</th>
          <th scope="col" class="num">Count</th>
          <th scope="col"><span class="visually-hidden">Actions</span></th>
        </tr>
      </thead>
      <tbody>
        {#each rows as row (row.id)}
          <tr>
            <td class="email">{row.email}</td>
            <td>{titleCase(row.role)}</td>
            <td>{fullDate(row.first_requested_at)}</td>
            <td>{fullDate(row.last_requested_at)}</td>
            <td class="num">{row.count}</td>
            <td>
              <button class="delete" aria-label="Delete the request from {row.email}" onclick={() => ask(row)}>Delete</button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  {/if}
</main>

{#if deleting}
  <ConfirmDialog
    title="Delete this request?"
    body="The request from {deleting.email} is removed from the list. If they ask again it comes back."
    confirmLabel="Delete"
    danger
    {busy}
    error={deleteError}
    onConfirm={confirmDelete}
    onCancel={() => (deleting = null)}
  />
{/if}

<style>
  main {
    max-width: 900px;
    margin: 0 auto;
    padding: var(--s8) var(--s4) 4.5rem;
  }
  h1 {
    margin: 0 0 var(--s2);
    font-size: 24px;
  }
  .lede,
  .muted {
    margin: 0 0 var(--s4);
    color: var(--ink-soft);
    font-size: 13.5px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13.5px;
  }
  th,
  td {
    text-align: left;
    padding: var(--s2) var(--s3) var(--s2) 0;
    border-bottom: 1px solid var(--line);
  }
  th {
    color: var(--ink-faint);
    font-weight: 600;
    font-size: 12.5px;
  }
  .email {
    word-break: break-all;
  }
  .num {
    text-align: right;
  }
  .delete {
    font: inherit;
    font-size: 13px;
    height: 28px;
    padding: 0 var(--s3);
    border: 1px solid var(--line);
    border-radius: var(--r-sm);
    background: var(--page);
    color: var(--mark);
    cursor: pointer;
  }
  .delete:hover {
    background: var(--wash);
  }
</style>
