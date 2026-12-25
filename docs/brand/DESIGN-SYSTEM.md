# Design system

See it live: sign in as Super Admin and open `/brand`. Contrast figures: [CONTRAST.md](CONTRAST.md).

## Where things are

| File | Role |
|---|---|
| `scripts/gen.py`, `scripts/emit.py` | Calculate the colours and write `static/css/tokens.css`. Change colours here only |
| `scripts/build_brand.sh` | Rebuilds the tokens and the contrast table |
| `static/css/tokens.css` | Generated. The only file with colour values |
| `static/css/fonts.css` | Self-hosted fonts and the matching stand-in font |
| `static/css/app.css` | Components |
| `static/css/print.css` | A4 documents |
| `tnhr/brand.py` | Reads the tokens for email, the manifest and saved documents |
| `scripts/build_images.js` | Rebuilds the PNG icons and the share picture (needs Playwright) |
| `scripts/check_colours.py` | Fails when a colour is written anywhere else. Runs in CI |

`emit.py` adds names the product also needs: text and focus on navy panels, gold and
danger fills, secondary buttons, charts, overlays, and black versions of every text colour for print.

## Rules

1. Use names that describe a job (`--tn-text-primary`), never a palette step (`--tn-navy-500`). A test checks this.
2. Mint and gold are text only on navy. On light surfaces they are a fill with navy text. Mint is for actions, gold for highlights.
3. The focus ring is mint-700 on light and mint-400 on navy. Never remove it.
4. A status has an icon with its own shape and a word: circle and tick, triangle and mark, octagon and cross. Use `pill()` and `note()`.
5. Inputs use `--tn-border-component`. `--tn-border-subtle` is decoration.
6. Bangla: line height 1.65 or more, no letter spacing. These rules sit in the last cascade layer so nothing can undo them.
7. Money and counts use tabular digits: class `num`, or `n: 1` on a table column.
8. IDs and codes use `code()`, which sets JetBrains Mono.
9. A balance or total shows its pending part beside it, with class `pend`.
10. Motion uses the three duration tokens, moves only position and opacity, and stops with the reduced-motion setting. Tilt is 8° at most, for a mouse only. No WebGL.
    No `backdrop-filter` over scrolling content except the phone's bottom bar: blur makes many phones drop frames.
11. Illustrations: `static/js/art.js` holds one original set. Use them on empty, finished and not-found screens only, through
    `empty(title, text, action, 'name')`. One gold part each, rounded navy line, colours from tokens. None may look like a compass
    or the logo. Leave them out of forms, tables, dashboards, exams and small panels.

## Old files

The previous stylesheet, fonts and the WebGL layer are kept in `docs/brand/archive/` and are not sent to visitors.
