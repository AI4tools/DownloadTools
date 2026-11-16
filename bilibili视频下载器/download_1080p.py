#!/usr/bin/env python
"""
Batch download bilibili videos at 1080p (H.264 video + AAC audio) as MP4.

Input lines (videos.txt or --targets) can be any of:
    BV1XMsG6QEip                       bare BV id
    av117613736756059                 bare av id
    https://www.bilibili.com/video/.. full link (comments / ?p= / &  all kept)
    立贤不立长                          a title / keyword -> searched on bilibili
    立贤不立长 [2]                      same, but take the 2nd search hit

Uses yt-dlp. Premium-only formats (4K/HDR/1080P60) are avoided on purpose:
format 30080 is the highest non-premium AVC 1080p stream.

Usage:
    python download_1080p.py [--url-file videos.txt] [--out-dir downloads]
                             [--targets BV1xx "标题" ...] [--limit 3] [--jobs 2]
                             [--resolve-only] [--cookies-from-browser "edge:Profile 2"]
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import pathlib
import re
import sys
import time

try:
    from yt_dlp import YoutubeDL
except ImportError:  # pragma: no cover
    sys.exit("yt-dlp is required: pip install -U yt-dlp")

# Highest non-premium AVC (H.264) 1080p video + best m4a audio.
# The short side must be >= 1080 px, so portrait videos (1080x1920) match too;
# the long side stays <= 1920 px, which excludes the premium-only 4K/HDR tiers
# and the premium 1080P60 streams.
_SHORT = "[width>=1080][height>=1080]"
_LONG = "[width<=1920][height<=1920]"
FMT = (
    f"bv*{_SHORT}{_LONG}[vcodec^=avc1]+ba[ext=m4a]/"
    f"bv*{_SHORT}{_LONG}+ba[ext=m4a]/"
    f"bv*{_SHORT}{_LONG}+ba/"
    f"bv*{_SHORT}+ba/"          # vertical videos where only one side is capped
    f"bv*[vcodec^=avc1]+ba/"     # last resort: best AVC video, any size
    f"b"
)

# Only the "work1" Edge profile is allowed to be used for cookies.
# Edge folder name is "Profile 2"; the display name is "worker1".
ALLOWED_PROFILES = {"profile 2", "worker1"}

DEFAULT_TARGETS = [
    "BV1bzsV6nEM6",
    "BV1XMsG6QEip",
    "BV1Trs363ET6",
]

BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
AV_RE = re.compile(r"\bav(\d{6,})", re.IGNORECASE)
URL_RE = re.compile(r"https?://[^\s]+")
# "标题 [3]" or "标题 #3" -> pick the N-th search hit (1-based)
PICK_RE = re.compile(r"^(.*?)\s*(?:\[|\()#?\s*(\d{1,2})\s*(?:\]|\))$", re.S)


def normalize_target(line: str) -> str:
    """Turn one input line into a bilibili URL.

    Full links pass through untouched (keeps ?p= / &t= / comments).
    Bare BV/av ids get expanded to a canonical video URL.
    Anything else is treated as a search keyword for bilibili search.
    """
    text = line.strip()
    if not text:
        return ""

    url = URL_RE.search(text)
    if url:
        return url.group(0)

    m = BV_RE.search(text)
    if m:
        return f"https://www.bilibili.com/video/{m.group(1)}"

    m = AV_RE.search(text)
    if m:
        return f"https://www.bilibili.com/video/av{m.group(1)}"

    # printf-style yt-dlp shortcuts: "bilisearch3:keyword"
    if text.lower().startswith(("bilisearch", "bilisearchall")):
        return text

    # otherwise: a title / keyword to search for
    return f"bilisearch3:{text}"


def read_targets(args) -> list[str]:
    """Collect raw input lines from the targets file and the command line."""
    lines: list[str] = []
    if args.url_file:
        p = pathlib.Path(args.url_file)
        if not p.exists():
            sys.exit(f"url file not found: {p}")
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
    lines.extend(args.targets or [])
    if not lines:
        lines = list(DEFAULT_TARGETS)
    return lines[: args.limit] if args.limit else lines


def pick_from_line(line: str) -> tuple[str, int]:
    """"标题 [2]" -> ("标题", 2); otherwise (line, 1)."""
    m = PICK_RE.match(line)
    if m and m.group(1).strip():
        return m.group(1).strip(), int(m.group(2))
    return line, 1


def resolve_search(term: str, index: int = 1, limit: int = 5) -> tuple[str, dict]:
    """Search bilibili for a keyword and return the N-th video result."""
    import requests  # local import: only needed for title lookups

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.bilibili.com/",
        }
    )
    session.get("https://www.bilibili.com/", timeout=20)  # buvid cookies
    res = session.get(
        "https://api.bilibili.com/x/web-interface/search/type",
        params={"search_type": "video", "keyword": term, "page": 1},
        timeout=30,
    )
    data = res.json()
    if data.get("code") != 0:
        raise RuntimeError(f"bilibili search failed: {data.get('code')} {data.get('message')}")

    hits = (data.get("data") or {}).get("result") or []
    if not hits:
        raise RuntimeError(f"no search results for {term!r}")
    if index > len(hits):
        raise RuntimeError(
            f"only {len(hits)} result(s) for {term!r}, cannot take #{index}"
        )

    hit = hits[index - 1]
    title = re.sub(r"<[^>]+>", "", hit.get("title", ""))
    return f"https://www.bilibili.com/video/{hit['bvid']}", {
        "keyword": term,
        "rank": index,
        "title": title,
        "author": hit.get("author"),
        "duration": hit.get("duration"),
    }


def resolve_line(line: str, limit: int = 5) -> tuple[str, dict]:
    """Resolve one input line to (url, meta)."""
    term, index = pick_from_line(line)
    if term.lower().startswith(("bilisearch", "bilisearchall")):
        return term, {"keyword": term}
    url = normalize_target(term)
    if not url.startswith("bilisearch"):
        return url, {}
    # strip the yt-dlp prefix and search through the API so we can rank hits
    keyword = term.split(":", 1)[1] if ":" in term else term
    return resolve_search(keyword, index=index, limit=limit)


def parse_browser_spec(spec: str) -> tuple[str, str | None]:
    """"edge" or "edge:Profile 2" -> (browser, profile)."""
    if not spec:
        return "", None
    if ":" in spec:
        browser, profile = spec.split(":", 1)
        return browser.strip(), profile.strip() or None
    return spec.strip(), None


def assert_allowed_profile(spec: str) -> None:
    """Only the work1 Edge profile may be used to read cookies."""
    browser, profile = parse_browser_spec(spec)
    if browser.lower() != "edge" or (profile or "").lower() not in ALLOWED_PROFILES:
        sys.exit(
            "Refusing to read cookies from anything other than edge's work1 profile.\n"
            f"  got: {spec!r}\n"
            '  use: --cookies-from-browser "edge:Profile 2"  (worker1)\n'
            "  or pass an explicit cookies.txt with --cookies"
        )


def av_to_bv(aid: str) -> str | None:
    """Convert an av number to its BV id through the public API."""
    import requests

    try:
        res = requests.get(
            "https://api.bilibili.com/x/web-interface/view",
            params={"aid": aid},
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"
                ),
                "Referer": "https://www.bilibili.com/",
            },
            timeout=20,
        )
        data = res.json()
        if data.get("code") == 0:
            return data["data"]["bvid"]
    except Exception:  # noqa: BLE001
        return None
    return None


def canonical_key(url: str, meta: dict) -> str:
    """Identity of a video, so a BV id and its av alias dedupe to one entry."""
    bv = BV_RE.search(url)
    if bv:
        return bv.group(1)
    av = AV_RE.search(url)
    if av:
        return av_to_bv(av.group(1)) or f"av{av.group(1)}"
    return url


def base_opts(args) -> dict:
    opts: dict = {
        "format": FMT,
        "merge_output_format": "mp4",
        "outtmpl": os.path.join(args.out_dir, "%(title).120B [%(id)s].%(ext)s"),
        "restrictfilenames": False,
        "windowsfilenames": True,
        "noplaylist": True,           # one video per URL, even for multi-part (分P)
        "ignoreerrors": False,
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 4,
        "continuedl": True,
        "noprogress": bool(args.quiet),
        "quiet": bool(args.quiet),
        "no_warnings": True,
        "overwrites": False,
        "postprocessors": [
            {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"},
        ],
        "ffmpeg_location": args.ffmpeg_location,
    }
    if args.cookies_from_browser:
        browser, profile = parse_browser_spec(args.cookies_from_browser)
        opts["cookiesfrombrowser"] = (browser, profile, None, None)
    if args.cookies:
        opts["cookiefile"] = args.cookies
    return opts


def download_one(url: str, args, index: int, total: int, meta: dict | None = None) -> dict:
    opts = base_opts(args)
    if args.quiet:
        opts["logger"] = _NullLogger()
    print(f"\n=== [{index}/{total}] {url}", flush=True)
    started = time.time()
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if info is None:
            return {"url": url, "ok": False, "error": "no info returned"}
        path = ydl.prepare_filename(info)
        root, _ = os.path.splitext(path)
        final = root + ".mp4"
        fmt = (info.get("requested_formats") or [info])[0]
        w, h = fmt.get("width"), fmt.get("height")
        result = {
            "url": url,
            "ok": os.path.exists(final),
            "title": info.get("title"),
            "id": info.get("id"),
            "resolution": f"{w}x{h}" if w and h else str(info.get("resolution")),
            "short_side": min(w, h) if w and h else None,
            "width": w,
            "height": h,
            "vcodec": fmt.get("vcodec") or info.get("vcodec"),
            "acodec": (info.get("requested_formats") or [info, {}])[-1].get("acodec"),
            "path": final,
            "bytes": os.path.getsize(final) if os.path.exists(final) else 0,
            "seconds": round(time.time() - started, 1),
        }
        if meta:
            result["resolved_from"] = meta
        return result


class _NullLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        print("ERROR:", msg, file=sys.stderr, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Download bilibili videos at 1080p (BV id, av id, link or title)"
    )
    ap.add_argument("--url-file", "--targets-file", dest="url_file",
                    help="text file, one entry per line: BV id, av id, link, or title")
    ap.add_argument("--targets", "--urls", dest="targets", nargs="*",
                    help="BV id / av id / link / title (added after the file)")
    ap.add_argument("--out-dir", default="downloads")
    ap.add_argument("--limit", type=int, default=0, help="only the first N entries")
    ap.add_argument("--jobs", type=int, default=2, help="parallel downloads (default 2)")
    ap.add_argument("--resolve-only", action="store_true",
                    help="only print the resolved URL per entry, download nothing")
    ap.add_argument("--cookies-from-browser", default=None,
                    help='browser for cookies; only "edge:Profile 2" (work1) is allowed')
    ap.add_argument("--cookies", default=None, help="path to a cookies.txt file")
    ap.add_argument("--ffmpeg-location", default=None)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--summary", default="download-summary.json")
    args = ap.parse_args()

    if args.cookies_from_browser:
        assert_allowed_profile(args.cookies_from_browser)

    raw = read_targets(args)
    print(f"out dir: {os.path.abspath(args.out_dir)}")
    print(f"entries: {len(raw)}")

    jobs: list[tuple[str, dict]] = []
    seen: dict[str, str] = {}
    for line in raw:
        try:
            url, meta = resolve_line(line)
        except Exception as exc:  # noqa: BLE001
            jobs.append(("", {"input": line, "error": str(exc)}))
            print(f"[FAIL] {line!r} -> {exc}")
            continue
        if meta.get("keyword"):
            print(f"[MATCH] {line!r} -> {url}  "
                  f"({meta.get('title')} / {meta.get('author')})")
        if url:
            key = canonical_key(url, meta)
            if key in seen:
                print(f"[SKIP] {line!r} is the same video as {seen[key]!r}, skipping")
                continue
            seen[key] = line
        jobs.append((url, {"input": line, **meta}))
    total = len(jobs)
    print(f"videos : {total}" + (f" ({len(raw)} entries, duplicates merged)"
                                 if len(raw) != total else ""))
    print(f"format : {FMT}")

    if args.resolve_only:
        for url, meta in jobs:
            print(f"{meta.get('input')!r:30s} -> {url or 'UNRESOLVED'}")
        return 0 if all(u for u, _ in jobs) else 1

    os.makedirs(args.out_dir, exist_ok=True)

    results: list[dict] = []
    runnable = [(i, u, m) for i, (u, m) in enumerate(jobs) if u]
    if args.jobs > 1 and len(runnable) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
            futs = {
                ex.submit(download_one, u, args, i + 1, total, m): (i, u, m)
                for i, u, m in runnable
            }
            for fut in concurrent.futures.as_completed(futs):
                i, u, m = futs[fut]
                try:
                    results.append(fut.result())
                except Exception as exc:  # noqa: BLE001
                    results.append({"url": u, "ok": False, "error": str(exc),
                                    "resolved_from": m})
    else:
        for i, u, m in runnable:
            try:
                results.append(download_one(u, args, i + 1, total, m))
            except Exception as exc:  # noqa: BLE001
                results.append({"url": u, "ok": False, "error": str(exc),
                                "resolved_from": m})

    for url, meta in jobs:
        if not url:
            results.append({"url": "", "ok": False,
                            "error": meta.get("error"), "resolved_from": meta})

    def order(r):
        src = (r.get("resolved_from") or {}).get("input")
        return raw.index(src) if src in raw else 99

    results.sort(key=order)
    pathlib.Path(args.summary).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("\n=== summary ===")
    ok = 0
    short_1080 = 0
    for r in results:
        src = (r.get("resolved_from") or {}).get("input") or r.get("url")
        if r.get("ok"):
            ok += 1
            short_1080 += 1 if (r.get("short_side") or 0) >= 1080 else 0
            print(
                f"[OK]   {r['resolution']} {r['vcodec']} {r['acodec']}  "
                f"{r['bytes'] / 1048576:.1f} MiB  {r['seconds']}s  {r['path']}"
            )
            print(f"       from {src!r}")
        else:
            print(f"[FAIL] {src!r}  {r.get('error') or 'download incomplete'}")
    print(f"\n{ok}/{total} downloaded, {short_1080}/{total} at 1080p or better "
          f"(short side >= 1080).")
    print(f"summary: {os.path.abspath(args.summary)}")
    return 0 if ok == total and short_1080 == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
