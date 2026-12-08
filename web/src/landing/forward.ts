import { startCounting } from './analytics'
import { wireForms, wireStickyCta } from './request'

// Links from before the front page (https://HOST/#/docs/…) open the app at /app/ instead of
// this page: the server never sees the part after #.
if (location.hash.startsWith('#/')) location.replace(`/app/${location.hash}`)
else {
  wireForms()
  wireStickyCta()
  startCounting()
}
