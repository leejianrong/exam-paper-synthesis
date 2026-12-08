# Page-view counts (GoatCounter)

The public front page counts its visits with [GoatCounter](https://www.goatcounter.com/), run
by us in the stack (`goatcounter` service in `deploy/compose.yaml`), not the hosted service.
It sets no cookies and stores no IP addresses: a visit is a path, a referrer, a browser and
screen size and a country, and returning visitors are told apart by a hash that changes daily.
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
- Memory: one Go binary, about 20–30 MB; the container is capped at 64 MB.

## Set up (once)

1. In Cloudflare DNS for `examsmith.app`, add an **A** record `stats` → the droplet's IPv4,
   **DNS only** (grey cloud), so Caddy can get its certificate.
2. In `deploy/.env`: `STATS_HOST=stats.examsmith.app`.
3. `docker compose up -d` (starts `goatcounter`, reloads Caddy with the new site).
4. Create the site and your login (the password is asked for, never typed on the command line):

   ```sh
   docker compose exec -it goatcounter goatcounter db create site \
     -db sqlite+/home/goatcounter/goatcounter-data/goatcounter.sqlite3 \
     -vhost stats.examsmith.app -user.email you@example.com
   ```

5. Open `https://stats.examsmith.app`, sign in, and in **Settings** turn on "Ignore IPs" for
   your own address if you like. Load `https://examsmith.app/`: the visit shows within a minute.
