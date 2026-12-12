# Page-view counts (GoatCounter)

The public front page counts its visits with [GoatCounter](https://www.goatcounter.com/), run
by us in the stack (`goatcounter` service in `deploy/compose.yaml`), not the hosted service.
It sets no cookies and stores no IP address with the counts: a visit is a path, a referrer, a
browser and screen size and a country. To tell a repeat visit from a new one, GoatCounter holds
the visitor's IP address and user agent in memory for up to 8 hours (written to its database
only if the service stops in that time, and deleted at the next start); bot visits keep their
user agent.
The signed-in app is not counted.

What is counted:

- Visits to `/` (the front page; later the blog and topic pages).
- Clicks on **Request access** (`request-access`) and the header's **Sign in** (`sign-in`),
  from the `data-goatcounter-click` attributes in `web/landing.html`.

How it fits together:

- `web/src/landing/analytics.ts` adds `<script src="/count.js" data-goatcounter="/count">` to
  the page, only in a production build on a real host (never on localhost, so dev and e2e
  runs count nothing).
- Caddy sends `/count` and `/count.js` to the `goatcounter` container with
  `Host: STATS_HOST`, so the script and its beacons are same-origin and the CSP stays `'self'`.
- The dashboard is at `https://STATS_HOST` (it has its own sign-in). The counts live in a
  SQLite file on the `goatcounter_data` volume and are not backed up.
- Memory: one Go binary, about 20–30 MB idle; the container is capped at 96 MB with
  `GOMEMLIMIT=72MiB`.
- Caddy strips any `X-Real-Ip` or `Cf-Connecting-Ip` a visitor sends, so GoatCounter takes the
  address from `X-Forwarded-For` (Caddy's own), and a visitor cannot fake theirs.

## Set up (once)

Create the site *before* the service starts: until a site exists, GoatCounter shows a set-up
form to anyone who opens `STATS_HOST`.

1. In Cloudflare DNS for `examsmith.app`, add an **A** record `stats` → the droplet's IPv4,
   **DNS only** (grey cloud), so Caddy can get its certificate.
2. In `deploy/.env`: `STATS_HOST=stats.examsmith.app`.
3. Create the site and your login with a one-off container (the password is asked for, never
   typed on the command line). `-createdb` makes the empty database on the first run; without
   it GoatCounter stops with "database doesn't exist":

   ```sh
   docker compose pull goatcounter
   docker compose run --rm -it goatcounter db create site -createdb \
     -db sqlite+/home/goatcounter/goatcounter-data/goatcounter.sqlite3 \
     -vhost stats.examsmith.app -user.email you@example.com
   ```

4. `docker compose up -d` (starts `goatcounter`, reloads Caddy with the new site).
5. Open `https://stats.examsmith.app` and sign in. Load `https://examsmith.app/`: the visit
   shows within a minute.
