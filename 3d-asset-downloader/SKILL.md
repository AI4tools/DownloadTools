---
name: 3D Asset Downloader
description: Find and download free/CC 3D scenes, models, props, PBR textures and HDRIs from Sketchfab, Poly Haven, Fab, Unity Asset Store and similar sites. Covers browser-session downloads, bulk batches, license checks, rate limits, file organization, and Blender lite/decimate preparation.
---

# 3D Asset Downloader

Use this skill whenever the user asks to **find/download 3D scenes, factory or
post-apocalyptic environments, props, materials, HDRIs, or asset packs**.

The goal is to get real files onto disk, verify licenses, and leave a clean,
documented folder — not to hand-build a scene from primitives.

## Non-negotiable rules

1. **Check the license before downloading.** CC0 / CC-BY: commercial use is
   allowed (CC-BY needs attribution). CC-BY-NC: non-commercial only.
   CC-BY-NC-SA: non-commercial + derivative must use the same license.
   "Free Standard" / Fab / Unity: read the specific EULA; free ≠ commercial.
2. **Never bypass a login, paywall, or CAPTCHA.** Use the user's already
   logged-in browser profile, or hand the tab to the user (`browse.handoff`).
3. **Do not bulk-download hundreds of random recommendation-feed models.**
   Recommendation pages are algorithmic and change every load. Filter by
   keyword, face count, license, and downloadable flag; confirm a sensible
   count with the user (10 / 50 / 100).
4. **Keep provenance.** Every downloaded set gets a `README.md` with model
   name, author, source URL, license, file format and any caveats.
5. **Respect rate limits.** Sketchfab archive generation allows roughly
   10 requests/minute; a `429` means wait 60 seconds. Do not hammer it.

## Output layout

```
assets/
  sketchfab/<set-name>/        # scenes/models/parts + README.md
  polyhaven/                   # blend/gltf + textures/ + hdri/
  fab/<set-name>/              # manual/handoff downloads
```

## A. Sketchfab (browser session, free downloadable models)

Prerequisite: a Chromium-family browser connected through the `browse`
extension and **logged in to Sketchfab**.

```js
// tools.browse.status()
// If offline, launch the browse-enabled Edge profile (adjust profile name):
// Start-Process msedge -ArgumentList '--profile-directory="Profile 2"'
```

### A1. Search candidates (public API, no auth)

```
https://api.sketchfab.com/v3/search?type=models&q=abandoned%20factory&downloadable=true&sort_by=-likeCount&count=24
```

Filter results by:
- `isDownloadable === true`
- `faceCount` (e.g. > 200000 for scene scans)
- `license.label` (`CC Attribution`, `CC0`, `Free Standard`, ...)
- `uid` not already downloaded

### A2. Get archive URLs (same-origin, needs session)

Run `scripts/sketchfab_batch.js` through `browse.eval` on a Sketchfab tab,
after editing its `IDS` array. It returns `{name, uid, status, url}`.
The endpoint is:

```
https://sketchfab.com/i/archives/latest?archiveType=glb&model=<uid>&textureMaxResolution=4096
```

It needs cookies plus the `X-CsrfToken` header (read from the
`sb_csrftoken` cookie). The JS does this.

Run in **batches of 3–5** models (9 s apart) to avoid eval timeouts and 429s.
If `status` is 429, wait 60 s and retry.

### A3. Trigger the download

For each returned signed S3 URL, open a new tab:

```js
// tools.browse.navigate({ url, group: "sf-downloads", waitUntil: "commit" })
// ERR_ABORTED is EXPECTED: the response is an attachment and Chrome downloads it.
```

The file lands in the browser's default Downloads folder
(commonly `C:\Users\pc\Downloads`). Poll with shell, then move it.

### A4. Fallbacks

- `400` + `No glb archive exists with this texture resolution`:
  retry `textureMaxResolution=2048`, then `1024`, then
  `archiveType=usdz`.
- Some models only offer USDZ or the original format. USDZ is importable in
  Blender via `bpy.ops.wm.usd_import(filepath=...)`.
- GLB downloads are usually a single `.glb`; USDZ is a single `.usdz`.

### A5. Verify and move

- Ignore/clean `.crdownload` leftovers.
- Copy to `assets/sketchfab/<set>/` with normalized lowercase names.
- Write/append the README table (name / author / faces / license / format).
- Heavy scans (2M+ faces) should be opened alone; use
  `scripts/blender_lite.py` to decimate first.

## B. Poly Haven (CC0, no auth)

Public API, no login:

```
https://api.polyhaven.com/assets?t=models|textures|hdris
https://api.polyhaven.com/files/<asset-id>
```

Run:

```sh
python scripts/polyhaven_download.py \
  --type models \
  --ids modular_factory_facade,overhead_crane,modular_chainlink_fence \
  --res 2k \
  --out assets/polyhaven
```

What it does:
- models: downloads the `.blend` plus its `include` textures (placed next to
  the blend so `//textures/...` resolves), or glTF with `--format gltf`.
- textures: downloads Diffuse / nor_gl / Rough / Displacement for the requested
  resolution.
- hdris: downloads the `.hdr` at the requested resolution.
- `--search "factory"` lists matching asset ids instead of downloading.

CC0: no attribution required, but crediting Poly Haven is good practice.

## C. Fab / Unity Asset Store / paid marketplaces

These cannot be reliably scraped or downloaded with an anonymous HTTP call:

| Site | Auth | Download route | Automation |
|---|---|---|---|
| Fab | Epic account | Fab library / UE launcher / bridge | `browse.handoff` to the user, or UE/Fab CLI if available |
| Unity Asset Store | Unity account | Unity Editor → Package Manager / My Assets | use the Unity MCP/editor; no public direct URL |
| CGTrader / TurboSquid / Free3D | account / paid | site download | manual or handoff |
| BlenderKit | account + add-on | BlenderKit add-on | use the add-on/API token, not scraping |
| Kenney / Quaternius / ambientCG | usually none | direct download | verify URL pattern per site |

For these, open the page, use `browse.handoff` for login/purchase, then let the
browser download. Keep the receipt/license note in the README.

## D. Post-processing

Decimate + make a light Blender file:

```sh
blender -b -P scripts/blender_lite.py -- input.glb output.blend 0.2
```

- Imports GLB or USDZ.
- Decimates every mesh (ratio arg, e.g. 0.15–0.3).
- Scales any texture ≥ 8192 down to 4096.
- Sets solid viewport shading, saves the `.blend`.

Organize a Downloads folder:

```sh
python scripts/organize_downloads.py \
  --src "C:\Users\pc\Downloads" \
  --dst "assets/sketchfab/scenes" \
  --map map.json
```

`map.json` is `{ "downloaded name.glb": "clean_name.glb", ... }`.

## E. License cheat sheet

See `references/licenses.md` and `references/sites.md` for the detailed notes.

- **CC0** — commercial OK, no attribution.
- **CC-BY** — commercial OK, credit author + source + license.
- **CC-BY-NC** — non-commercial only.
- **CC-BY-NC-SA** — non-commercial + share-alike on derivatives.
- **Free Standard / Fab Free** — per-asset EULA; do not assume commercial.

## F. Blender import

- GLB: `File → Import → glTF 2.0 (.glb)`.
- USDZ: `File → Import → Universal Scene Description (.usdz)`
  (`bpy.ops.wm.usd_import`).
- FBX: `File → Import → FBX`.
- Large scans: open alone, decimate, avoid Material Preview on 8 GB VRAM with
  8K textures (it can hang the UI; use Solid view or the lite file).
