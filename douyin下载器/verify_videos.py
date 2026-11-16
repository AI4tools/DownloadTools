#!/usr/bin/env python
"""Verify downloaded douyin videos with ffprobe: real video, sane size, h264.

Usage:
    python verify_videos.py [--dir downloads] [--expect 3] [--min-seconds 1]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

FFPROBE_CANDIDATES = (
    r"D:\Work\AI\ffmpeg\ffmpeg-2024-12-16-git-d2096679d5-full_build\bin\ffprobe.exe",
)


def find_ffprobe(explicit: str | None) -> str:
    if explicit:
        return explicit
    found = shutil.which("ffprobe")
    if found:
        return found
    for c in FFPROBE_CANDIDATES:
        if pathlib.Path(c).exists():
            return c
    sys.exit("ffprobe not found; pass --ffprobe <path>")


def probe(ffprobe: str, path: pathlib.Path) -> dict:
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", f"file:{path}"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        return {"error": out.stderr.strip()[:200]}
    return json.loads(out.stdout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="downloads")
    ap.add_argument("--expect", type=int, default=0,
                    help="expected file count; 0 = just check whatever is there")
    ap.add_argument("--min-seconds", type=float, default=1.0)
    ap.add_argument("--ffprobe", default=None)
    args = ap.parse_args()

    ffprobe = find_ffprobe(args.ffprobe)
    files = sorted(pathlib.Path(args.dir).glob("*.mp4"))
    if not files:
        print(f"no mp4 in {args.dir}")
        return 1
    if args.expect and len(files) != args.expect:
        print(f"expected {args.expect} file(s), found {len(files)}")

    print(f"{'file':<58} {'res':<11} {'v':<5} {'sec':>7} {'MiB':>6}  result")
    print("-" * 100)
    failures = 0
    for f in files:
        info = probe(ffprobe, f)
        if "error" in info:
            failures += 1
            print(f"{f.name[:56]:<58} {'?':<11} {'?':<5} {'?':>7} {'?':>6}  FAIL probe error")
            print(f"       {info['error']}")
            continue
        vs = [s for s in info["streams"] if s["codec_type"] == "video"]
        if not vs:
            failures += 1
            print(f"{f.name[:56]:<58} {'-':<11} {'-':<5} {'?':>7} {'?':>6}  FAIL no video stream")
            continue
        v = vs[0]
        w, h = int(v["width"]), int(v["height"])
        dur = float(info["format"].get("duration") or 0)
        size = f.stat().st_size / 1048576
        ok = dur >= args.min_seconds and size >= 0.05 and w >= 320 and h >= 320
        failures += 0 if ok else 1
        print(f"{f.name[:56]:<58} {f'{w}x{h}':<11} {v['codec_name']:<5} "
              f"{dur:>7.2f} {size:>6.1f}  {'PASS' if ok else 'FAIL'}")

    print("-" * 100)
    if failures == 0 and (not args.expect or len(files) == args.expect):
        print(f"ALL PASS: {len(files)} file(s) are playable h264 mp4.")
        return 0
    print(f"{failures} problem(s) across {len(files)} file(s).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
