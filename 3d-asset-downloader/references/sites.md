# Site capabilities and download routes

## Sketchfab

**Best for:** free downloadable photogrammetry scans, game-ready kits, props,
abandoned/industrial environments.

- Search (public): `https://api.sketchfab.com/v3/search?type=models&q=<q>&downloadable=true&sort_by=-likeCount&count=24`
- Model detail: `https://api.sketchfab.com/v3/models/<uid>`
- Archive URL (needs login session + CSRF):
  `https://sketchfab.com/i/archives/latest?archiveType=glb&model=<uid>&textureMaxResolution=4096`
- Auth: cookies from a logged-in Chromium/Edge profile driven by the `browse`
  extension, plus `X-CsrfToken` from the `sb_csrftoken` cookie.
- Formats: GLB, USDZ, original (OBJ/FBX/…). Use GLB for Blender.
- Resolutions: 4096 → 2048 → 1024. Some models only have one.
- Rate limit: roughly 10 archive requests/minute; `429` = wait 60 s.
- `400` + `No glb archive exists with this texture resolution`:
  retry lower resolution, then `archiveType=usdz`.
- Download: open the signed S3 URL in a new tab (`browse.navigate`).
  `ERR_ABORTED` is expected and means the download started.
- Files land in the browser's Downloads folder; move them immediately.

Do not use the site's "recommended / suggested" feed as a download list: it is
personalized, changes on every load, mixes unrelated models, and has mixed
licenses. Use search filters instead.

## Poly Haven

**Best for:** CC0 HDRIs, PBR materials, and photoscanned props/facades.

- Assets: `https://api.polyhaven.com/assets?t=models|textures|hdris`
- Files: `https://api.polyhaven.com/files/<id>`
- No auth. Direct downloads. CC0.
- Blend downloads: download the `.blend` plus its `include` textures; place
  textures in a sibling `textures/` folder so `//textures/...` resolves.
- glTF downloads: keep the `textures/` and `.bin` relative paths next to the
  `.gltf`.
- Use `scripts/polyhaven_download.py`.

## Fab (Epic Games)

- Requires an Epic account; free and paid assets.
- No stable public direct-download URL. Options:
  - `browse.handoff` so the user signs in, then download from the Fab library.
  - UE Launcher / Fab plugin / UE editor.
- UE-format assets may need UE to export to FBX for Blender.
- License: Fab EULA per asset; free ≠ automatically commercial.

## Unity Asset Store

- Requires a Unity account and the Unity Editor.
- Route: Unity Editor → Package Manager → My Assets → Download/Import.
- No public direct URL; do not scrape.
- With Unity MCP/editor available, import into Unity then export FBX/GLB if
  Blender is the target.
- License: Standard Unity Asset Store EULA (single/multi entity); paid assets
  cannot be redistributed as raw files.

## CGTrader / TurboSquid / Free3D

- Mostly account-gated; many are paid.
- Use `browse.handoff` for login/purchase, then the site's download button.
- Check the specific license (royalty-free, editorial, etc.).

## BlenderKit

- Account + add-on; some free assets.
- Prefer the BlenderKit add-on's own download; do not scrape the website.

## Kenney / Quaternius / ambientCG

- Often CC0 / public-domain.
- Download pages are direct; verify the license on each page.
- ambientCG: PBR materials and HDRIs, direct ZIP downloads.

## General

- Prefer GLB/glTF for Blender; USDZ imports via `bpy.ops.wm.usd_import`.
- Keep raw downloads and a normalized copy separate.
- For scans with 2M+ faces: open alone and decimate before combining.
- 8K textures + 1M+ faces can hang an 8 GB GPU in Material Preview; use Solid
  view or `scripts/blender_lite.py`.
