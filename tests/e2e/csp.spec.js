import { test, expect } from '@playwright/test'
import { openClassic, newBlankPaper, exportPdf } from './helpers.js'
import fs from 'node:fs'
import { CSP_ORIGIN } from './ports.js'

/**
 * The Content-Security-Policy is real and nothing the app needs is blocked by it.
 *
 * Runs against the production-shaped server (built SPA + API on one origin, :8001), because the
 * policy comes from the API: the Vite dev server (:5173) never sends it. Every `securitypolicy-
 * violation` in every frame (the preview iframe included) fails the test.
 */
const ORIGIN = CSP_ORIGIN

async function collectViolations(page) {
  await page.addInitScript(() => {
    window.__csp = window.__csp || []
    document.addEventListener('securitypolicyviolation', (e) =>
      window.__csp.push(`${e.violatedDirective} ${e.blockedURI} ${e.sample ?? ''}`),
    )
  })
  const consoleRefusals = []
  page.on('console', (m) => {
    if (/Content Security Policy|Refused to/i.test(m.text())) consoleRefusals.push(m.text())
  })
  return async () => {
    const found = [...consoleRefusals]
    for (const frame of page.frames()) {
      found.push(...((await frame.evaluate(() => window.__csp ?? []).catch(() => [])) ?? []))
    }
    return found
  }
}

test('the app sends an enforcing policy with no unsafe script sources', async ({ request }) => {
  const res = await request.get(`${ORIGIN}/`)
  const csp = res.headers()['content-security-policy']
  expect(csp).toContain("object-src 'none'")
  const script = csp.split('; ').find((d) => d.startsWith('script-src '))
  expect(script).not.toContain('unsafe')
  expect(await res.text()).not.toMatch(/<script(?![^>]*\bsrc=)[^>]*>\s*\S/) // no inline scripts
})

test('editor, KaTeX preview, PDF export and the classic tray work under the policy', async ({ page }) => {
  const violations = await collectViolations(page)

  await page.goto(`${ORIGIN}/#/`)
  await newBlankPaper(page)
  await expect(page.getByLabel('Paper title')).toBeVisible()

  await page.getByRole('button', { name: 'Add question' }).click()
  const dialog = page.getByRole('dialog', { name: 'Add question' })
  await dialog.getByLabel('Topic').selectOption({ label: 'Fractions' })
  await dialog.getByRole('button', { name: /^Generate/ }).click()
  await expect(dialog.getByTestId('candidate')).toHaveCount(3)
  await dialog.getByRole('button', { name: 'Use this' }).first().click()
  await expect(page.getByTestId('question-block')).toHaveCount(1)

  // In-editor preview: a srcdoc iframe inheriting the policy; KaTeX must have run in it.
  await page.getByRole('button', { name: 'Preview' }).click()
  const frame = page.frameLocator('iframe[title="Print preview"]')
  await expect(frame.locator('html[data-katex-rendered="true"]')).toBeAttached()
  // all three hashed inline scripts executed: KaTeX itself is loaded in the frame
  expect(await frame.locator('html').evaluate(() => typeof window.katex?.renderToString)).toBe('function')
  // the preview iframe goes away on close, taking its recorded violations with it: read them now
  expect(await violations()).toEqual([])
  await page.getByRole('button', { name: 'Close preview' }).click()

  // The answer key view (EXA-162): the same printed HTML in a srcdoc iframe, typeset in place.
  await page.getByRole('group', { name: 'View' }).getByRole('button', { name: 'Answer key' }).click()
  const key = page.frameLocator('.keyview iframe.ready')
  await expect(key.locator('html[data-katex-rendered="true"]')).toBeAttached()
  expect(await violations()).toEqual([]) // before leaving the key view removes its iframe
  await page.getByRole('group', { name: 'View' }).getByRole('button', { name: 'Paper' }).click()

  // PDF export (Chromium renders it server-side; the download must still arrive).
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    exportPdf(page, 'Student paper (PDF)'),
  ])
  const bytes = fs.readFileSync(await download.path())
  expect(bytes.subarray(0, 4).toString('latin1')).toBe('%PDF')

  // Classic page: Preview opens the print HTML as a blob: tab, which inherits the policy.
  await openClassic(page, { api: ORIGIN, origin: ORIGIN })
  await page.getByRole('button', { name: 'Generate', exact: true }).click()
  await page.locator('article.card').first().getByRole('button', { name: 'Approve' }).click()
  const [popup] = await Promise.all([
    page.waitForEvent('popup'),
    page.getByRole('button', { name: 'Preview', exact: true }).click(),
  ])
  await expect(popup.locator('html[data-katex-rendered="true"]')).toBeAttached()

  expect(await violations()).toEqual([])
  expect(await (async () => {
    const out = []
    for (const f of popup.frames()) out.push(...(await f.evaluate(() => window.__csp ?? []).catch(() => [])))
    return out
  })()).toEqual([])
})

// EXA-188: the editor typesets maths itself with the fragment script (GET /render/katex.js,
// installed as an inline <script>), which only a hash in script-src lets run. The test above
// never reaches it (its question has no maths in the editor), which is how PR #289's production
// bug got past it: every formula stayed as LaTeX source and the browser logged a violation.
test('the editor typesets an MCQ fraction option with its own KaTeX under the policy', async ({ page }) => {
  const violations = await collectViolations(page)

  // A seeded P5 Booklet A whose multiple-choice options include a fraction.
  let paper = null
  for (let seed = 1; seed <= 20 && !paper; seed++) {
    const made = await page.request.post(`${ORIGIN}/documents/generate`, {
      data: { template: 'p1_booklet_a', level: 'P5', seed },
    })
    expect(made.ok()).toBeTruthy()
    const rec = await made.json()
    const fractionOption = rec.document.content.content.some(
      (n) =>
        n.type === 'templatedQuestion' &&
        n.attrs.question.question.parts.some((p) =>
          (p.answer?.options ?? []).some((o) => (o.text ?? '').includes('\\frac')),
        ),
    )
    if (fractionOption) paper = rec
    else await page.request.delete(`${ORIGIN}/documents/${rec.id}`)
  }
  expect(paper, 'no seed in 1..20 gave a fraction option').not.toBeNull()

  try {
    await page.goto(`${ORIGIN}/app/#/docs/${paper.id}`)
    await expect(page.getByLabel('Paper title')).toBeVisible()
    const option = page.locator('ol[aria-label="options"] .math-host[data-latex*="frac"]').first()
    await option.scrollIntoViewIfNeeded()
    // KaTeX ran: the formula is typeset in the host's shadow root, not left as LaTeX source.
    await expect
      .poll(() => option.evaluate((el) => !!el.shadowRoot?.querySelector('.katex')))
      .toBe(true)
    expect(await page.evaluate(() => typeof window.renderMathInElement)).toBe('function')

    await page.getByRole('button', { name: 'Preview' }).click()
    const frame = page.frameLocator('iframe[title="Print preview"]')
    await expect(frame.locator('html[data-katex-rendered="true"]')).toBeAttached()
    // the preview iframe goes away on close, taking its recorded violations with it: read them now
    expect(await violations()).toEqual([])
    await page.getByRole('button', { name: 'Close preview' }).click()

    await page.getByRole('group', { name: 'View' }).getByRole('button', { name: 'Answer key' }).click()
    const key = page.frameLocator('.keyview iframe.ready')
    await expect(key.locator('html[data-katex-rendered="true"]')).toBeAttached()

    expect(await violations()).toEqual([])
  } finally {
    // also on a failure or retry, so the shared store does not collect these papers
    await page.request.delete(`${ORIGIN}/documents/${paper.id}`)
  }
})
