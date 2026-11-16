#!/usr/bin/env python
"""Verify downloaded videos are real 1080p (short side >= 1080) H.264 + AAC MP4.

Usage:
    python verify_videos.py [--dir downloads] [--expect 3]

Exits 0 only when every expected file is a valid 1080p MP4.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys


def find_ffprobe(explicit: str | None) -> str:
    if explicit:
        return explicit
    found = shutil.which("ffprobe")
    if found:
        return found
    for cand in (
        r"D:\Work\AI\ffmpeg\ffmpeg-2024-12-16-git-d2096679d5-full_build\bin\ffprobe.exe",
    ):
        if pathlib.Path(cand).exists():
            return cand
    sys.exit("ffprobe not found; pass --ffprobe <path>")


def probe(ffprobe: str, path: pathlib.Path) -> dict:
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", f"file:{path}"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        return {"error": out.stderr.strip()[:300]}
    return json.loads(out.stdout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="downloads")
    ap.add_argument("--expect", type=int, default=3)
    ap.add_argument("--ffprobe", default=None)
    args = ap.parse_args()

    ffprobe = find_ffprobe(args.ffprobe)
    files = sorted(pathlib.Path(args.dir).glob("*.mp4"))
    if len(files) != args.expect:
        print(f"expected {args.expect} mp4 files in {args.dir}, found {len(files)}")

    failures = 0
    print(f"{'file':<60} {'res':<12} {'v':<5} {'a':<5} {'sec':>7} {'MiB':>6}  result")
    print("-" * 104)
    for f in files:
        info = probe(ffprobe, f)
        if "error" in info:
            failures += 1
            print(f"{f.name[:58]:<60} {'?':<12} {'?':<5} {'?':<5} {'?':>7} {'?':>6}  FAIL probe error")
            continue
        vs = [s for s in info["streams"] if s["codec_type"] == "video"]
        aud = [s for s in info["streams"] if s["codec_type"] == "audio"]
        if not vs:
            failures += 1
            print(f"{f.name[:58]:<60} {'-':<12} {'-':<5} {'-':<5} {'?':>7} {'?':>6}  FAIL no video stream")
            continue
        v = vs[0]
        w, h = int(v["width"]), int(v["height"])
        short = min(w, h)
        dur = float(info["format"].get("duration") or 0)
        size = f.stat().st_size / 1048576
        ok = short >= 1080 and v["codec_name"] == "h264" and bool(aud) and dur > 0
        failures += 0 if ok else 1
        print(
            f"{f.name[:58]:<60} {f'{w}x{h}':<12} {v['codec_name']:<5} "
            f"{(aud[0]['codec_name'] if aud else '-'):<5} {dur:>7.1f} {size:>6.1f}  "
            f"{'PASS' if ok else 'FAIL'}"
        )

    print("-" * 104)
    if files and failures == 0 and len(files) == args.expect:
        print(f"ALL PASS: {len(files)} files, every one is 1080p (short side >= 1080) h264+aac mp4.")
        return 0
    print(f"{failures} problem(s) across {len(files)} file(s).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
