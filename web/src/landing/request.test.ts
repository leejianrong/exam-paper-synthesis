import { describe, expect, it, vi } from 'vitest'
import { MESSAGES, outcomeOf, submitRequest } from './request'

function form(html: string): HTMLFormElement {
  document.body.innerHTML = `<form data-request-form>${html}</form>`
  return document.querySelector('form')!
}

describe('Request access form', () => {
  it('maps server statuses to outcomes', () => {
    expect(outcomeOf(201)).toBe('received')
    expect(outcomeOf(422)).toBe('invalid')
    expect(outcomeOf(429)).toBe('rate')
    expect(outcomeOf(500)).toBe('failed')
  })

  it('posts the email, role and honeypot as JSON', async () => {
    const fetcher = vi.fn().mockResolvedValue(new Response('{}', { status: 201 }))
    const f = form(
      '<input name="email" value=" a@example.com "><input type="radio" name="role" value="tutor" checked><input name="website" value="">',
    )
    expect(await submitRequest(f, fetcher)).toBe('received')
    const [url, init] = fetcher.mock.calls[0]
    expect(url).toBe('/access-requests')
    expect(JSON.parse(init.body)).toEqual({ email: 'a@example.com', role: 'tutor', website: '' })
  })

  it('treats a redirect as a failure, not a success', async () => {
    const redirected = { type: 'opaqueredirect', redirected: false, status: 0 } as Response
    const fetcher = vi.fn().mockResolvedValue(redirected)
    expect(await submitRequest(form('<input name="email" value="a@example.com">'), fetcher)).toBe('failed')
    expect(fetcher.mock.calls[0][1].redirect).toBe('manual')
  })

  it('never reports success when the request fails', async () => {
    const fetcher = vi.fn().mockRejectedValue(new TypeError('offline'))
    expect(await submitRequest(form('<input name="email" value="a@example.com">'), fetcher)).toBe('failed')
    expect(MESSAGES.failed).not.toMatch(/thanks/i)
  })
})
