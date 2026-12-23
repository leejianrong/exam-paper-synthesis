# Accounts and sign-in (W3a)

Social sign-in only (ADR-0022): **Google, Microsoft, GitHub**. No passwords are stored.

## Configure (environment)

| Variable | Meaning |
|---|---|
| `EXAM_OAUTH_{GOOGLE,MICROSOFT,GITHUB}_CLIENT_ID` / `_CLIENT_SECRET` | Both set ⇒ that provider is offered on the login page, as a "Sign in with Google / Microsoft / GitHub" button with the provider's mark (EXA-170). A failed sign-in returns to `#/login?error=<code>` (`denied`, `state`, `provider`, `rate_limited`, `not_configured`), which the page words in `web/src/lib/errors.ts` `signInErrorText`. |
| `EXAM_PUBLIC_URL` | The API's external base URL (default `http://localhost:8000`). Redirect URIs are built from it; `https://…` also turns on `Secure` cookies. |
| `EXAM_WEB_URL` | The web app's URL (default `http://localhost:5173`; in production `https://HOST/app`, since `/` is the public front page). The only place the API ever redirects to; its origin is the default CORS origin. |
| `EXAM_CORS_ORIGINS` | Optional comma-separated override of the allowed web origins. |
| `EXAM_AUTH_PATH` | SQLite accounts DB (default `~/.exam_engine/accounts.sqlite3`; Postgres arrives in W3b). |
| `EXAM_ALLOWED_EMAILS` | Optional invite list (EXA-186): comma-separated addresses and `@domain` entries, case-insensitive. Set ⇒ only an identity whose provider verifies an email on the list (so never Microsoft, which does not assert verification) may sign in or keep a session (a refused sign-in returns `error=invite_only` before any account is made or linked; a session of an address taken off the list is a 401 from then on). Unset or empty ⇒ open to everyone. |
| `EXAM_ADMIN_EMAILS` | The site's owners: comma-separated addresses, case-insensitive. An account whose provider-verified email is on the list may read and delete the front page's access requests (`GET` / `DELETE /access-requests`, the app's `#/requests`, "Access requests" in the account menu; `/auth/me` returns `is_owner`). Signed out is a 401, anyone else a 404. Under `EXAM_DEV_AUTH=1` an `X-Dev-Owner` address on the list counts. Unset or empty ⇒ nobody. |
| `EXAM_DEV_AUTH=1` | Local development stub: no sign-in, owner = `X-Dev-Owner` (default `local`). A valid session still wins. **Never set in production** — without it, anonymous requests are 401. If the login page is ever reached with it on, it shows a dashed "Development only" panel with "Continue without signing in" (EXA-170). |

## Register with each provider

Redirect (callback) URI: `{EXAM_PUBLIC_URL}/auth/{google|microsoft|github}/callback`.

- **Google**: OAuth client (Web application); scopes `openid email profile`.
- **Microsoft**: Entra app registration, accounts in any org directory and personal accounts ("common"); a client secret.
- **GitHub**: OAuth App (not a GitHub App); scopes `read:user user:email`.

## Behaviour worth knowing

- Flow: `/auth/{provider}/login` → provider → `/auth/{provider}/callback` → session cookie → web app. `state` is bound to the browser by an HttpOnly cookie (login CSRF) and PKCE S256 is used. The profile is read from the provider's userinfo endpoint with the access token just obtained from its token endpoint.
- Session: random token, stored hashed, 30 days; cookie `exam_session` is HttpOnly, SameSite=Lax. `POST /auth/logout` deletes it. `GET /auth/me` says who you are.
- Linking: a second provider reaches the same account **only** when both sides have a *verified* email (Google's `email_verified`; GitHub's primary verified address). Microsoft does not assert verification, so its email never links. An unverified email never links or claims an address.
- Documents, bank rows and assets are owned by the user id; a foreign id is always 404.

## Your data: export and deletion (W5)

Both are in the account menu (click your name). `GET /account/export` returns a zip: `account.json`, `documents/<id>.json`, `bank/<n>-<id>.json`, and every image as its original bytes in `assets/` with an `assets/index.json`. `DELETE /account` with body `{"confirm": "DELETE"}` erases the documents, images, bank rows, export-allowance events, sessions, linked sign-ins and the user row, then clears the cookie; anything else is a 422 and changes nothing. Signing in again with the same Google/Microsoft/GitHub identity afterwards starts a new, empty account (and a fresh export allowance).

## Export allowance (W3c)

PDF export is the expensive step (headless Chromium), so each account has a rolling allowance:

| Variable | Default | Meaning |
|---|---|---|
| `EXAM_EXPORT_LIMIT_PER_DAY` | 30 | PDF exports in the last 24 hours (`0` = unlimited) |
| `EXAM_EXPORT_LIMIT_PER_MINUTE` | 5 | PDF exports in the last minute (`0` = unlimited) |
| `EXAM_USAGE_PATH` | `~/.exam_engine/usage.sqlite3` | the ledger |

Over the limit ⇒ **429** with `Retry-After` and a plain message. Previews, conversion and everything else are free; a render that fails is refunded. `GET /auth/quota` reports what is left (the editor shows "N exports left today"). All PDF routes — documents and the classic `/export/*` — now require a signed-in owner and share this allowance and the concurrency cap.

## Database (W3b)

`EXAM_DATABASE_URL` (a Postgres connection string; in production the Compose stack builds it from `POSTGRES_PASSWORD`) switches **every** store — documents, assets, bank, accounts/sessions, export ledger — to Postgres; unset, they use the SQLite files above. Tables are created on first boot (idempotent, guarded by an advisory lock). Prepared statements are off, so a pgbouncer pooler in transaction mode would also work. `EXAM_DB_POOL_MAX` (default 5) sizes the per-process pool.

Tests: `EXAM_TEST_DATABASE_URL` enables the Postgres contract tests (each in its own throwaway schema); add `EXAM_TEST_BACKEND=postgres` to run the whole API suite on Postgres. CI does both. Locally: `docker run -d -p 55432:5432 -e POSTGRES_PASSWORD=pw -e POSTGRES_DB=exam postgres:16-alpine`.

Data in the SQLite files does not migrate automatically; the dev-stub owner `local` has no counterpart in a production database (accounts get fresh ids). `mathgen` keeps using the local SQLite bank.

## Content-Security-Policy (W5)

Every API response carries a CSP (`api/app/csp.py`; `/docs` is exempt and only exists outside production). Scripts: `'self'` plus the SHA-256 of the four inline print scripts (KaTeX, auto-render, bootstrap, paginator) and of the editor's fragment script (`GET /render/katex.js`, which the editor runs inline to typeset the questions it embeds) — no `'unsafe-inline'`, no `'unsafe-eval'`. Hashes rather than a nonce because the SPA is a static file and those scripts are identical for every document; the editor's preview iframe (`srcdoc`) and the classic page's `blob:` preview *inherit* the parent's policy, and the hashes let exactly those scripts run. Styles keep `'unsafe-inline'` (print HTML `<style>` blocks, `style` attributes); fonts and images are self/`data:`. If you change `render.py`'s inline scripts the hashes follow automatically (`inline_script_hashes()`); if you add a new inline script anywhere, `tests/test_csp.py` and `tests/e2e/csp.spec.js` fail. The e2e spec runs the built SPA (`VITE_API=`, as the Dockerfile builds it) and the API on one origin (:8001, `E2E_CSP_PORT`), because the Vite dev server never sends the policy; the policy needs no `EXAM_ENV=production`, the API sends it in every environment. It fails on any `securitypolicyviolation` in any frame or a console line naming the Content Security Policy, and covers the editor's own KaTeX (an MCQ fraction option), the preview, the answer key view, PDF export and the Classic page's preview.

## Rate limiting (W5)

`api/app/ratelimit.py`, in-process sliding windows keyed by client address (per machine, so N machines multiply the ceilings; the per-account export allowance is separate and database-backed).

| Variable | Default | Meaning |
|---|---|---|
| `EXAM_AUTH_LIMIT_PER_MINUTE` | 300 | every `/auth/*` request; over it → `429` + `Retry-After` |
| `EXAM_AUTH_ATTEMPTS_PER_MINUTE` | 30 | `login` + `callback` (each callback makes two provider calls); over it → redirect to the login page with `error=rate_limited` (+ `Retry-After`) |
| `EXAM_AUTH_FAILURES_PER_15_MIN` | 20 | failed sign-ins (forged/missing `state`, provider rejection); then that address cannot start or finish a sign-in for the rest of the window. Cancelling at the provider does not count |
| `EXAM_CLIENT_IP_HEADER` | unset | header the platform overwrites with the real client address (`CF-Connecting-IP` behind Cloudflare; unset on the droplet, where Caddy's `X-Forwarded-For` reaches uvicorn's proxy headers). Unset → the TCP peer. **Never set it where clients can reach the app directly** |

`0` disables a limit. The defaults are loose on purpose: a school shares one address, and a class of teachers signing in at 8 am must not lock each other out.

