// The Request access forms on the front page. Without JavaScript they post to
// /access-requests and the server redirects back with the outcome; with it, they post JSON and
// show the outcome in place. A success message only ever follows a 2xx from the server.

export type Outcome = 'received' | 'invalid' | 'rate' | 'failed'

export const MESSAGES: Record<Outcome, string> = {
  received: "Thanks. We've got your request and will email you when your invite is ready.",
  invalid: 'That email address doesn’t look right. Check it and try again.',
  rate: 'Too many requests from this connection. Try again in a few minutes.',
  failed: "Your request didn't go through. Check your connection and try again.",
}

export function outcomeOf(status: number): Outcome {
  if (status >= 200 && status < 300) return 'received'
  if (status === 422) return 'invalid'
  if (status === 429) return 'rate'
  return 'failed'
}

export async function submitRequest(form: HTMLFormElement, fetcher: typeof fetch = fetch): Promise<Outcome> {
  const data = new FormData(form)
  const body = {
    email: String(data.get('email') ?? '').trim(),
    role: String(data.get('role') ?? 'other'),
    website: String(data.get('website') ?? ''),
  }
  try {
    const res = await fetcher('/access-requests', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
      // A redirect is the no-JavaScript reply; followed, it would end on the front page (200)
      // and look like success without anything stored.
      redirect: 'manual',
    })
    if (res.type === 'opaqueredirect' || res.redirected) return 'failed'
    return outcomeOf(res.status)
  } catch {
    return 'failed'
  }
}

export function wireForms(doc: Document = document): void {
  for (const form of doc.querySelectorAll<HTMLFormElement>('form[data-request-form]')) {
    const status = form.querySelector<HTMLElement>('.form-status')
    const button = form.querySelector<HTMLButtonElement>('button[type="submit"]')
    form.addEventListener('submit', (event) => {
      event.preventDefault()
      if (!form.reportValidity()) return
      if (button) button.disabled = true
      void submitRequest(form).then((outcome) => {
        if (status) {
          status.textContent = MESSAGES[outcome]
          status.dataset.outcome = outcome
        }
        if (outcome === 'received') {
          form.querySelector('.request-row')?.setAttribute('hidden', '')
          doc.documentElement.dataset.requested = '1'
          doc.querySelector<HTMLElement>('[data-sticky-cta]')?.setAttribute('hidden', '')
        }
        if (button) button.disabled = false
      })
    })
  }
}

/** The phone-width "Request an invite" bar: shown only while no form is on screen. */
export function wireStickyCta(doc: Document = document): void {
  const bar = doc.querySelector<HTMLElement>('[data-sticky-cta]')
  const forms = [...doc.querySelectorAll('form[data-request-form]')]
  if (!bar || !forms.length || typeof IntersectionObserver === 'undefined') return
  const visible = new Set<Element>()
  const observer = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (e.isIntersecting) visible.add(e.target)
      else visible.delete(e.target)
    }
    bar.hidden = visible.size > 0 || doc.documentElement.dataset.requested === '1'
  })
  forms.forEach((f) => observer.observe(f))
}
