# Marketing site

The old landing page for **Exam Paper Synthesis** (now Examsmith).
It is a single, hand-authored, fully self-contained page — one `index.html` with
all CSS and JS inlined, system fonts, and inline SVG. **No external network
requests, no build step, no dependencies.** Open `site/index.html` directly in a
browser and it renders exactly as deployed.

## Files

- `index.html` — the entire page (styles, script, and illustrative SVGs inlined).
- `README.md` — this note.

## Not deployed

The page used to publish to GitHub Pages; that stopped when the repository went private,
because its calls to action point at the repository. It is kept as the starting point for an
examsmith.app landing page, which should invite people to request access instead.

## Editing

Edit `index.html` directly. Keep everything inline/local — do not add CDN links,
remote fonts, or external images, so the page stays offline-capable and
CSP-friendly.
