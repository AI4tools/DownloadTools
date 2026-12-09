#!/usr/bin/env python3
"""Copy downloaded 3D files into a clean folder, optionally renaming via a map.

Usage:
  python organize_downloads.py --src "C:\\Users\\pc\\Downloads" --dst assets/sketchfab/scenes
  python organize_downloads.py --src Downloads --dst assets/scenes --map map.json
  python organize_downloads.py --src Downloads --dst assets/scenes --move

map.json: {"abandoned_factory.glb": "abandoned_factory_pasha.glb", ...}
"""
import argparse
import json
import os
import re
import shutil

DEFAULT_EXTS = {".glb", ".gltf", ".usdz", ".fbx", ".obj", ".blend", ".zip"}


def safe_name(name):
    stem, ext = os.path.splitext(name)
    stem = re.sub(r"[^\w\-]+", "_", stem, flags=re.UNICODE).strip("_").lower()
    return (stem or "asset") + ext.lower()


def unique(path):
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{stem}_{i}{ext}"):
        i += 1
    return f"{stem}_{i}{ext}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--map", help="JSON object old-name -> new-name")
    ap.add_argument("--extensions", default=",".join(sorted(DEFAULT_EXTS)))
    ap.add_argument("--move", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    exts = {e if e.startswith(".") else "." + e for e in args.extensions.split(",") if e.strip()}
    mapping = {}
    if args.map:
        with open(args.map, encoding="utf-8") as fh:
            mapping = json.load(fh)

    os.makedirs(args.dst, exist_ok=True)
    copied = 0
    total = 0

    for name in sorted(os.listdir(args.src)):
        src = os.path.join(args.src, name)
        if not os.path.isfile(src):
            continue
        if name.lower().endswith(".crdownload"):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext not in exts:
            continue
        target_name = mapping.get(name)
        if args.map and not target_name:
            continue
        target_name = target_name or safe_name(name)
        dst = unique(os.path.join(args.dst, target_name))
        size = os.path.getsize(src)
        print(f"{'MOVE' if args.move else 'COPY'} {name} -> {os.path.basename(dst)} ({size / 1e6:.1f} MB)")
        if not args.dry_run:
            if args.move:
                shutil.move(src, dst)
            else:
                shutil.copy2(src, dst)
        copied += 1
        total += size

    print(f"\n{copied} files, {total / 1e9:.2f} GB -> {os.path.abspath(args.dst)}")


if __name__ == "__main__":
    main()
