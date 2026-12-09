#!/usr/bin/env python3
"""Poly Haven downloader (CC0, no auth).

Examples:
  python polyhaven_download.py --type models --ids modular_factory_facade,overhead_crane --res 2k --out assets/polyhaven
  python polyhaven_download.py --type textures --ids asphalt_02,rusty_corrugated_iron --res 2k --out assets/polyhaven
  python polyhaven_download.py --type hdris --ids the_sky_is_on_fire --res 4k --out assets/polyhaven
  python polyhaven_download.py --type models --search factory --res 2k
"""
import argparse
import json
import os
import sys
import time
import urllib.request

API = "https://api.polyhaven.com"
UA = {"User-Agent": "Mozilla/5.0 (3d-asset-downloader)"}


def get(url, retries=4, timeout=300):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            wait = 2 * (attempt + 1)
            print(f"  retry {attempt + 1}/{retries} in {wait}s: {exc}", flush=True)
            time.sleep(wait)
    raise last


def download(url, dest, label=""):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"  skip {os.path.basename(dest)}", flush=True)
        return
    print(f"  get  {label or os.path.basename(dest)}", flush=True)
    data = get(url)
    tmp = dest + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dest)
    print(f"  ok   {os.path.basename(dest)} ({len(data) / 1e6:.1f} MB)", flush=True)


def pick_format(mapping):
    for fmt in ("png", "jpg", "exr", "hdr"):
        if fmt in mapping:
            return mapping[fmt]
    return None


def list_assets(kind, search):
    data = json.loads(get(f"{API}/assets?t={kind}"))
    needle = search.lower()
    hits = []
    for aid, info in data.items():
        hay = " ".join(
            [aid, info.get("name", ""), " ".join(info.get("tags", [])), " ".join(info.get("categories", []))]
        ).lower()
        if needle in hay:
            hits.append((aid, info.get("name", ""), info.get("polycount"), info.get("max_resolution")))
    for aid, name, poly, maxres in sorted(hits):
        print(f"{aid} | {name} | {poly} tris | max {maxres}")
    print(f"\n{len(hits)} matches. Use --ids ... to download.")
    return hits


def download_model(aid, res, out, fmt="blend"):
    files = json.loads(get(f"{API}/files/{aid}"))
    if fmt == "gltf":
        node = files.get("gltf", {}).get(res, {}).get("gltf")
        if not node:
            raise SystemExit(f"{aid}: no gltf at {res}")
        base = os.path.join(out, "gltf", aid)
        download(node["url"], os.path.join(base, os.path.basename(node["url"])), f"{aid} gltf")
        for rel, info in (node.get("include") or {}).items():
            download(info["url"], os.path.join(base, rel), f"{aid} {rel}")
        return

    node = files.get("blend", {}).get(res, {}).get("blend")
    if not node:
        raise SystemExit(f"{aid}: no blend at {res}")
    blend_path = os.path.join(out, f"{aid}_{res}.blend")
    download(node["url"], blend_path, f"{aid} blend")
    # Keep the blend's //textures/... relative paths valid.
    for rel, info in (node.get("include") or {}).items():
        download(info["url"], os.path.join(out, "textures", os.path.basename(rel)), f"{aid} {os.path.basename(rel)}")


def download_texture(aid, res, out, maps):
    files = json.loads(get(f"{API}/files/{aid}"))
    for map_name in maps:
        node = files.get(map_name, {}).get(res)
        if not node:
            print(f"  {aid}: no {map_name} at {res}", flush=True)
            continue
        chosen = pick_format(node)
        if not chosen:
            continue
        download(chosen["url"], os.path.join(out, "textures", os.path.basename(chosen["url"])), f"{aid} {map_name}")


def download_hdri(aid, res, out):
    files = json.loads(get(f"{API}/files/{aid}"))
    node = files.get("hdri", {}).get(res, {}).get("hdr")
    if not node:
        raise SystemExit(f"{aid}: no hdr at {res}")
    download(node["url"], os.path.join(out, "hdri", os.path.basename(node["url"])), f"{aid} hdr")


def main():
    ap = argparse.ArgumentParser(description="Download Poly Haven CC0 assets.")
    ap.add_argument("--type", choices=["models", "textures", "hdris"], default="models")
    ap.add_argument("--ids", help="comma-separated Poly Haven asset ids")
    ap.add_argument("--search", help="list matching ids instead of downloading")
    ap.add_argument("--res", default="2k", choices=["1k", "2k", "4k", "8k"])
    ap.add_argument("--out", default="assets/polyhaven")
    ap.add_argument("--format", choices=["blend", "gltf"], default="blend")
    ap.add_argument("--maps", default="Diffuse,nor_gl,Rough,Displacement")
    args = ap.parse_args()

    if args.search and not args.ids:
        list_assets(args.type, args.search)
        return
    if not args.ids:
        ap.error("--ids is required (or use --search)")

    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    print(f"{len(ids)} {args.type} -> {out} @ {args.res}", flush=True)

    for aid in ids:
        print(f"\n[{aid}]", flush=True)
        if args.type == "models":
            download_model(aid, args.res, out, args.format)
        elif args.type == "textures":
            download_texture(aid, args.res, out, [m.strip() for m in args.maps.split(",") if m.strip()])
        else:
            download_hdri(aid, args.res, out)

    print("\ndone.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
