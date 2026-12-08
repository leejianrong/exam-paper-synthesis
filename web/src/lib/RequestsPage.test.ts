import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/svelte'
import RequestsPage from './RequestsPage.svelte'
import type { AccessRequest } from './accessRequests'

const fetchMock = vi.fn()
const reply = (body: unknown, status = 200) =>
  Promise.resolve(new Response(body === null ? null : JSON.stringify(body), { status }))

const ROWS: AccessRequest[] = [
  {
    id: 'r2',
    email: 'ben@example.com',
    role: 'parent',
    first_requested_at: '2026-11-02T01:00:00+00:00',
    last_requested_at: '2026-11-20T01:05:00+00:00',
    count: 3,
  },
  {
    id: 'r1',
    email: 'ann@example.com',
    role: 'teacher',
    first_requested_at: '2026-11-01T01:00:00+00:00',
    last_requested_at: '2026-11-01T01:00:00+00:00',
    count: 1,
  },
]

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => vi.unstubAllGlobals())

describe('RequestsPage', () => {
  it('lists the requests: email, role, first and last requested, count', async () => {
    fetchMock.mockImplementation(() => reply(ROWS))
    render(RequestsPage)
    const table = await screen.findByRole('table')
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(2)
    const cells = within(rows[0]).getAllByRole('cell').map((c) => c.textContent?.trim())
    expect(cells.slice(0, 2)).toEqual(['ben@example.com', 'Parent'])
    expect(cells[2]).toMatch(/2 Nov 2026/)
    expect(cells[3]).toMatch(/20 Nov 2026/)
    expect(cells[4]).toBe('3')
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/access-requests$/)
  })

  it('says when there are none', async () => {
    fetchMock.mockImplementation(() => reply([]))
    render(RequestsPage)
    expect(await screen.findByText('No one has asked for access yet.')).toBeInTheDocument()
  })

  it('deletes a request after confirming', async () => {
    fetchMock.mockImplementationOnce(() => reply(ROWS)).mockImplementationOnce(() => reply(null, 204))
    render(RequestsPage)
    await fireEvent.click(await screen.findByRole('button', { name: 'Delete the request from ann@example.com' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Delete this request?' })
    await fireEvent.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(screen.queryByText('ann@example.com')).not.toBeInTheDocument())
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[1]
    expect(url).toMatch(/\/access-requests\/r1$/)
    expect(init.method).toBe('DELETE')
  })

  it('cancelling keeps the request', async () => {
    fetchMock.mockImplementation(() => reply(ROWS))
    render(RequestsPage)
    await fireEvent.click(await screen.findByRole('button', { name: 'Delete the request from ann@example.com' }))
    await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByText('ann@example.com')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('a failed delete says so in the dialog and keeps the row', async () => {
    fetchMock.mockImplementationOnce(() => reply(ROWS)).mockImplementationOnce(() => reply({ detail: 'x' }, 500))
    render(RequestsPage)
    await fireEvent.click(await screen.findByRole('button', { name: 'Delete the request from ann@example.com' }))
    await fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    const dialog = screen.getByRole('alertdialog')
    expect(await within(dialog).findByRole('alert')).toHaveTextContent("The request wasn't deleted.")
    expect(screen.getByText('ann@example.com')).toBeInTheDocument()
  })

  it('a failed load says so and can try again', async () => {
    fetchMock.mockImplementationOnce(() => reply({ detail: 'x' }, 500)).mockImplementationOnce(() => reply(ROWS))
    render(RequestsPage)
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load the access requests.")
    await fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('table')).toBeInTheDocument()
  })
})
