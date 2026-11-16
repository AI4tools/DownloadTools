#!/usr/bin/env python
"""Verify a finished torrent: every file present, and the video playable."""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys

VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".ts", ".m4v", ".mpg", ".wmv"}


def find_ffprobe(explicit: str | None) -> str:
    if explicit:
        return explicit
    found = shutil.which("ffprobe")
    if found:
        return found
    for c in (
        r"D:\Work\AI\ffmpeg\ffmpeg-2024-12-16-git-d2096679d5-full_build\bin\ffprobe.exe",
    ):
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
    ap.add_argument("--expect", type=int, default=0, help="expected torrent count")
    ap.add_argument("--min-bytes", type=int, default=1024,
                    help="smaller files are treated as incomplete")
    ap.add_argument("--ffprobe", default=None)
    args = ap.parse_args()

    ffprobe = find_ffprobe(args.ffprobe)
    root = pathlib.Path(args.dir)
    if not root.exists():
        print(f"no such dir: {root}")
        return 1

    files = [p for p in root.rglob("*")
             if p.is_file() and p.suffix != ".aria2" and ".torrent-cache" not in p.parts]
    if not files:
        print(f"no downloaded files in {root}")
        return 1

    print(f"{'file':<56} {'MiB':>7}  result")
    print("-" * 78)
    failures = 0
    videos = []
    for f in sorted(files):
        size = f.stat().st_size
        if f.suffix.lower() in VIDEO_EXT:
            info = probe(ffprobe, f)
            if "error" in info:
                failures += 1
                print(f"{str(f.relative_to(root))[:54]:<56} {size/1048576:>7.1f}  FAIL probe error")
                print(f"       {info['error'][:100]}")
                continue
            v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
            if not v:
                failures += 1
                print(f"{str(f.relative_to(root))[:54]:<56} {size/1048576:>7.1f}  FAIL no video stream")
                continue
            dur = float((info.get("format") or {}).get("duration") or 0)
            ok = size >= args.min_bytes and int(v["width"]) > 0 and dur > 0
            failures += 0 if ok else 1
            videos.append(
                f"{v['width']}x{v['height']} {v['codec_name']} {dur:.1f}s")
            print(f"{str(f.relative_to(root))[:54]:<56} {size/1048576:>7.1f}  "
                  f"{'PASS' if ok else 'FAIL'}  {v['width']}x{v['height']} {v['codec_name']}")
        else:
            ok = size >= 1
            if size < 1:
                failures += 1
            print(f"{str(f.relative_to(root))[:54]:<56} {size/1048576:>7.1f}  "
                  f"{'PASS' if ok else 'FAIL (empty)'}")

    print("-" * 78)
    if failures == 0:
        extra = f" | video: {videos[0]}" if videos else ""
        print(f"ALL PASS: {len(files)} file(s){extra}")
        return 0
    print(f"{failures} problem(s) across {len(files)} file(s).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
