# Brand files

The Examsmith mark, "Paper Anvil": a ticked exam paper on an anvil, white on the verify green
(`#0f7a57`, the `--verify` token) with a 3.5/16 corner radius. Inter is the only typeface.

| File | Use |
|------|-----|
| `mark-white-on-green.svg` | The app icon; copied to `web/public/favicon.svg` |
| `mark-green.svg`, `mark-black.svg`, `mark-white-on-black.svg` | The mark without its tile, or in one colour |
| `lockup-horizontal.svg`, `lockup-black.svg` | Mark and wordmark (outlined), for documents and slides |
| `icon-512.png` | Source of `web/public/apple-touch-icon.png` (put on a full green square: iOS fills transparent corners with black) |
| `social-1080.png` | Profile picture for social accounts |

In the app the mark is `web/src/lib/BrandMark.svelte`, and on the front page an inline SVG in
`web/landing.html`. Both use the same paths, coloured by tokens, so a new version of the mark
means updating those two and the favicon files.
