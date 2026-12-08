// Cookieless page-view counts for the public pages (GoatCounter on our own server; see
// docs/deploy/ANALYTICS.md). The counter's script and endpoint are same-origin (/count.js,
// /count), so the CSP's script-src 'self' covers them. Only a production build on a real host
// counts: dev servers, e2e runs and local previews never load the script.
export function shouldCount(prod: boolean, hostname: string): boolean {
  return prod && !/^(localhost|127\.|\[::1\]$|0\.0\.0\.0$)/.test(hostname)
}

export function startCounting(doc: Document = document): void {
  if (!shouldCount(import.meta.env.PROD, doc.location.hostname)) return
  const script = doc.createElement('script')
  script.async = true
  script.src = '/count.js'
  script.dataset.goatcounter = '/count'
  doc.head.append(script)
}
