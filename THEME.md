# Theme and colours

Palette: paper / navy / brass, IBM Plex Sans + Mono.

| Token (CSS var) | Default | Use |
|---|---|---|
| `--paper` | #F4F5F1 | page background |
| `--surface` | #FFFFFF | cards, inputs |
| `--ink` | #16213A | body text |
| `--ink-soft` | #5B6579 | secondary text |
| `--primary` | #23345A | links, primary UI |
| `--primary-hover` | #182444 | primary hover |
| `--accent` | #7F5923 | eyebrows, focus ring (dark brass) |
| `--line` | #E1E3DC | borders, grid |
| `--dark` | #0F1728 | navy sections, admin sidebar |
| brass `#C9A36A` | fixed in CSS | `.btn-brass`, header button, spotlight progress bar |

## Where to change them
- **Without code (live):** Admin > Site settings > Colours. Saved in the DB and applied via `theme.ts`.
- **Defaults for new installs:** `backend/app/defaults.py` -> `SETTINGS["theme"]`, and the matching `DEFAULT_THEME` in `frontend/src/admin/SitePage.tsx` (used by "Reset to defaults"), and `:root` in `frontend/src/index.css` (used before the API loads).
- **Brass accent:** `#C9A36A` / navy `#0F1728` appear in `index.css` (`.btn-brass`, `.hd-btn`, `.tm-bar`). Search and replace to re-brand the button colour.
- **Chart colours:** `.viz-root` in `index.css` (`--viz-series`, `--viz-grid`, light and dark).
- **Fonts:** the `@import` and `--font-sans` / `--font-mono` at the top of `index.css`.

## Reusable pieces
`.btn-brass` buttons, `.eyebrow` labels, `.bg-grid` hero grid, configurable header (`.hd-*`, Admin > Site > Header), spotlight video banner, demo-request form, admin shell and `ui.tsx` components, cookie-free telemetry.
Keep the palette in sync across the three places listed under "Defaults for new installs".
