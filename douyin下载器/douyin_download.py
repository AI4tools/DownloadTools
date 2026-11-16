#!/usr/bin/env python
"""
Batch download douyin (抖音) videos.

How it works (cookie-free):
    share text / short link / full link / 19-digit id
      -> resolve to the aweme id (v.douyin.com 302 is followed)
      -> mobile feed API  api5-normal-c-hl.amemv.com/aweme/v1/feed/?aweme_id=..&aid=1128
      -> pick the best H.264 stream from video.bit_rate / video.play_addr
      -> GET aweme/v1/play/?video_id=<uri>&ratio=720p  (no watermark copy)
      -> save as MP4, then ffprobe verify

Why not the web API: www.douyin.com/aweme/v1/web/aweme/detail/ answers
403 "Blocked by ArgusSecurityPlugin Uifid/Signature Not Found" unless a_bogus
is signed by the site's VM, so the mobile feed path is used instead.

Quality: without a login douyin serves at most 720p (the `ratio=1080p`
endpoint actually returns 576x1024). `has_watermark` is true on the metadata
object, but the aweme/v1/play/ endpoint yields the clean copy.

Usage:
    python douyin_download.py [--url-file douyin.txt] [--out-dir downloads]
                              [--targets "链接/分享文案/ID" ...] [--limit 3]
                              [--jobs 2] [--resolve-only] [--proxy http://...]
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
    import requests
except ImportError:  # pragma: no cover
    sys.exit("requests is required: pip install requests")

UA_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
UA_PC = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"
)

FEED_HOSTS = ("api5-normal-c-hl.amemv.com", "aweme.snssdk.com")
PLAY_ENDPOINT = "https://aweme.snssdk.com/aweme/v1/play/"

ID_RE = re.compile(r"\b(\d{19})\b")
URL_RE = re.compile(r"https?://[^\s，。、]+")

DEFAULT_TARGETS = []


# --------------------------------------------------------------------------- input
def extract_target(line: str) -> tuple[str, str]:
    """Return (kind, value) where kind is 'id' | 'url' | 'keyword'."""
    text = line.strip()
    if not text:
        return "", ""
    url = URL_RE.search(text)
    if url:
        return "url", url.group(0)
    m = ID_RE.search(text)
    if m:
        return "id", m.group(1)
    return "keyword", text


def resolve_url_to_id(url: str, proxy: dict | None, timeout: int = 25) -> str:
    """Follow v.douyin.com short links and pull the 19-digit aweme id out."""
    m = ID_RE.search(url)
    if m and "douyin.com" in url:
        return m.group(1)

    session = requests.Session()
    session.headers.update({"User-Agent": UA_MOBILE})
    if proxy:
        session.proxies = proxy
    resp = session.get(url, timeout=timeout, allow_redirects=True)
    final = resp.url
    m = ID_RE.search(final)
    if m:
        return m.group(1)
    for pat in (r'"aweme_id":"(\d{19})"', r"/video/(\d{19})", r"/share/video/(\d{19})"):
        m = re.search(pat, resp.text or "")
        if m:
            return m.group(1)
    raise RuntimeError(f"cannot find a douyin video id in {final}")


def search_id(keyword: str, proxy: dict | None) -> str:
    """Best-effort: use douyin's htmlmap 'new video' pages to find an id."""
    session = requests.Session()
    session.headers.update({"User-Agent": UA_PC})
    if proxy:
        session.proxies = proxy
    for page in range(1, 4):
        url = f"https://www.douyin.com/htmlmap/newvideo_0_{page}"
        resp = session.get(url, timeout=25)
        ids = re.findall(r"douyin\.com/video/(\d{19})", resp.text or "")
        if ids:
            print(f"[SEARCH] {keyword!r}: 关键词无法精确命中，先取列表第一个 {ids[0]}")
            return ids[0]
    raise RuntimeError(
        f"keyword lookup failed for {keyword!r}; pass the share link or the 19-digit id instead"
    )


# --------------------------------------------------------------------------- api
def fetch_detail(aweme_id: str, proxy: dict | None, timeout: int = 25) -> dict:
    """Mobile feed API: no cookie, no a_bogus signature needed."""
    last_err = ""
    for host in FEED_HOSTS:
        url = f"https://{host}/aweme/v1/feed/?aweme_id={aweme_id}&aid=1128"
        try:
            resp = requests.get(url, headers={"User-Agent": UA_MOBILE},
                                timeout=timeout, proxies=proxy)
            if resp.status_code != 200:
                last_err = f"{host}: HTTP {resp.status_code}"
                continue
            data = resp.json()
            detail = data.get("aweme_detail") or (data.get("aweme_list") or [None])[0]
            if detail and detail.get("video"):
                return detail
            last_err = f"{host}: empty detail (status_code={data.get('status_code')})"
        except Exception as exc:  # noqa: BLE001
            last_err = f"{host}: {exc}"
    raise RuntimeError(f"douyin feed API failed for {aweme_id} ({last_err})")


def candidate_streams(detail: dict) -> list[dict]:
    """Best-first list of downloadable streams for this aweme."""
    v = detail.get("video") or {}
    cands: list[dict] = []

    # 1) explicit bit_rate ladder, H.264 only (H.265 may not play everywhere)
    for b in v.get("bit_rate") or []:
        if b.get("is_h265"):
            continue
        pa = b.get("play_addr") or {}
        urls = pa.get("url_list") or []
        if urls:
            cands.append({
                "url": urls[0],
                "quality": b.get("gear_name"),
                "width": pa.get("width"),
                "height": pa.get("height"),
                "bitrate": b.get("bit_rate"),
                "kind": "bit_rate",
            })

    # 2) plain play_addr (progressive mp4)
    pa = v.get("play_addr") or {}
    for u in pa.get("url_list") or []:
        cands.append({
            "url": u,
            "quality": v.get("ratio"),
            "width": pa.get("width"),
            "height": pa.get("height"),
            "bitrate": None,
            "kind": "play_addr",
        })

    # 3) play endpoint (clean copy, no watermark)
    uri = pa.get("uri")
    if uri:
        cands.append({
            "url": f"{PLAY_ENDPOINT}?video_id={uri}&ratio=720p&line=0",
            "quality": "play-720p",
            "width": pa.get("width"),
            "height": pa.get("height"),
            "bitrate": None,
            "kind": "play_endpoint",
        })

    def rank(c):
        # bigger frame first, then the clean play endpoint as a tie-breaker
        return (
            (c.get("width") or 0) * (c.get("height") or 0),
            c.get("bitrate") or 0,
            1 if c["kind"] == "play_endpoint" else 0,
        )

    cands.sort(key=rank, reverse=True)
    return cands


# --------------------------------------------------------------------------- download
def download_stream(url: str, dest: pathlib.Path, proxy: dict | None,
                    timeout: int = 60) -> int:
    head = {
        "User-Agent": UA_MOBILE,
        "Referer": "https://www.douyin.com/",
        "Accept": "*/*",
    }
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, headers=head, timeout=timeout, proxies=proxy, stream=True) as r:
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} for {url[:80]}")
        ctype = r.headers.get("Content-Type", "")
        if "video" not in ctype and "octet-stream" not in ctype:
            raise RuntimeError(f"not a video response ({ctype})")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    tmp.replace(dest)
    return dest.stat().st_size


def build_name(desc: str, aweme_id: str) -> str:
    """Keep the id intact at the end; only shorten the description."""
    desc = re.sub(r"[\r\n\t]+", " ", desc or "").strip()
    desc = re.sub(r'[<>:"/\\|?*#]', "_", desc)
    desc = re.sub(r"\s{2,}", " ", desc).strip(" ._")
    suffix = f" [{aweme_id}]"
    room = 100 - len(suffix) - len(".mp4")   # keep full paths comfortable
    desc = desc[:max(room, 10)].strip(" ._") or "douyin"
    return desc + suffix


def probe(path: pathlib.Path) -> dict:
    ffprobe = os.environ.get("FFPROBE") or "ffprobe"
    try:
        out = __import__("subprocess").run(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name,width,height",
             "-show_entries", "format=duration,size", "-of", "json",
             f"file:{path}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if out.returncode == 0:
            data = json.loads(out.stdout)
            s = (data.get("streams") or [{}])[0]
            f = data.get("format") or {}
            return {
                "resolution": f"{s.get('width')}x{s.get('height')}",
                "vcodec": s.get("codec_name"),
                "duration": round(float(f.get("duration") or 0), 2),
                "bytes": int(f.get("size") or path.stat().st_size),
            }
    except FileNotFoundError:
        pass
    except Exception:  # noqa: BLE001
        pass
    return {"resolution": "-", "vcodec": "-", "duration": None,
            "bytes": path.stat().st_size}


def download_one(aweme_id: str, args, index: int, total: int, meta: dict | None = None) -> dict:
    meta = meta or {}
    print(f"\n=== [{index}/{total}] {aweme_id}", flush=True)
    started = time.time()
    try:
        detail = fetch_detail(aweme_id, args.proxy_dict)
    except Exception as exc:  # noqa: BLE001
        return {"id": aweme_id, "ok": False, "error": str(exc), "resolved_from": meta}

    v = detail.get("video") or {}
    desc = detail.get("desc") or aweme_id
    author = (detail.get("author") or {}).get("nickname")
    duration_ms = v.get("duration") or 0
    print(f"    {desc[:50]}  |  {author}  |  {round(duration_ms / 1000, 1)}s")

    if detail.get("images") and not v.get("play_addr"):
        return {"id": aweme_id, "ok": False, "title": desc, "author": author,
                "error": "image post (图集), not a video", "resolved_from": meta}

    name = build_name(desc, aweme_id)
    dest = pathlib.Path(args.out_dir) / f"{name}.mp4"

    cands = candidate_streams(detail)
    if not cands:
        return {"id": aweme_id, "ok": False, "title": desc, "author": author,
                "error": "no downloadable stream", "resolved_from": meta}

    last_err = ""
    for cand in cands[:6]:
        try:
            size = download_stream(cand["url"], dest, args.proxy_dict)
        except Exception as exc:  # noqa: BLE001
            last_err = f"{cand['kind']}: {exc}"
            continue
        got = probe(dest)
        if size < 10_000 or got["resolution"] in ("-", "0x0"):
            last_err = f"{cand['kind']}: bad output ({got['resolution']}, {size} bytes)"
            dest.unlink(missing_ok=True)
            continue
        return {
            "id": aweme_id,
            "ok": True,
            "title": desc,
            "author": author,
            "duration": got["duration"] or round(duration_ms / 1000, 2),
            "resolution": got["resolution"],
            "vcodec": got["vcodec"],
            "quality_label": cand["quality"],
            "stream_kind": cand["kind"],
            "path": str(dest),
            "bytes": got["bytes"],
            "seconds": round(time.time() - started, 1),
            "resolved_from": meta,
        }
    return {"id": aweme_id, "ok": False, "title": desc, "author": author,
            "error": last_err or "all candidate streams failed", "resolved_from": meta}


# --------------------------------------------------------------------------- main
def read_targets(args) -> list[str]:
    lines: list[str] = []
    if args.url_file:
        p = pathlib.Path(args.url_file)
        if not p.exists():
            sys.exit(f"target file not found: {p}")
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
    lines.extend(args.targets or [])
    return lines[: args.limit] if args.limit else lines


def main() -> int:
    ap = argparse.ArgumentParser(description="Download douyin videos")
    ap.add_argument("--url-file", "--targets-file", dest="url_file",
                    help="one entry per line: share text / short link / full link / 19-digit id")
    ap.add_argument("--targets", "--urls", dest="targets", nargs="*", help="same, inline")
    ap.add_argument("--out-dir", default="downloads")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--resolve-only", action="store_true",
                    help="only print id / author / best quality, download nothing")
    ap.add_argument("--proxy", default=None, help="e.g. http://127.0.0.1:7897")
    ap.add_argument("--summary", default="douyin-summary.json")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    args.proxy_dict = {"http": args.proxy, "https": args.proxy} if args.proxy else None

    raw = read_targets(args)
    if not raw:
        sys.exit("no targets given (use --targets or --url-file)")
    print(f"out dir: {os.path.abspath(args.out_dir)}")
    print(f"entries: {len(raw)}")

    jobs: list[tuple[str, dict]] = []
    seen: dict[str, str] = {}
    for line in raw:
        kind, value = extract_target(line)
        if not kind:
            continue
        try:
            if kind == "url":
                aweme_id = resolve_url_to_id(value, args.proxy_dict)
            elif kind == "id":
                aweme_id = value
            else:
                aweme_id = search_id(value, args.proxy_dict)
        except Exception as exc:  # noqa: BLE001
            jobs.append(("", {"input": line, "error": str(exc)}))
            print(f"[FAIL] {line!r} -> {exc}")
            continue
        if aweme_id in seen:
            print(f"[SKIP] {line!r} is the same video as {seen[aweme_id]!r}, skipping")
            continue
        seen[aweme_id] = line
        jobs.append((aweme_id, {"input": line}))

    total = len(jobs)
    print(f"videos : {total}" + (f" ({len(raw)} entries, duplicates merged)"
                                 if len(raw) != total else ""))

    if args.resolve_only:
        for aweme_id, meta in jobs:
            if not aweme_id:
                print(f"{meta.get('input')!r:30s} -> UNRESOLVED ({meta.get('error')})")
                continue
            try:
                detail = fetch_detail(aweme_id, args.proxy_dict)
                v = (detail.get("video") or {})
                best = candidate_streams(detail)
                q = f"{best[0]['width']}x{best[0]['height']}" if best else "-"
                print(
                    f"{meta.get('input')!r:30s} -> {aweme_id}  "
                    f"{(detail.get('desc') or '')[:32]}  | best={q}  "
                    f"wm={v.get('has_watermark')}"
                )
            except Exception as exc:  # noqa: BLE001
                print(f"{meta.get('input')!r:30s} -> {aweme_id}  RESOLVE ERR {exc}")
        return 0 if all(u for u, _ in jobs) else 1

    os.makedirs(args.out_dir, exist_ok=True)
    results: list[dict] = []
    runnable = [(i, u, m) for i, (u, m) in enumerate(jobs) if u]
    if args.jobs > 1 and len(runnable) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
            futs = {ex.submit(download_one, u, args, i + 1, total, m): (i, u, m)
                    for i, u, m in runnable}
            for fut in concurrent.futures.as_completed(futs):
                i, u, m = futs[fut]
                try:
                    results.append(fut.result())
                except Exception as exc:  # noqa: BLE001
                    results.append({"id": u, "ok": False, "error": str(exc),
                                    "resolved_from": m})
    else:
        for i, u, m in runnable:
            try:
                results.append(download_one(u, args, i + 1, total, m))
            except Exception as exc:  # noqa: BLE001
                results.append({"id": u, "ok": False, "error": str(exc),
                                "resolved_from": m})

    for aweme_id, meta in jobs:
        if not aweme_id:
            results.append({"id": "", "ok": False, "error": meta.get("error"),
                            "resolved_from": meta})

    def order(r):
        src = (r.get("resolved_from") or {}).get("input")
        return raw.index(src) if src in raw else 99

    results.sort(key=order)
    pathlib.Path(args.summary).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== summary ===")
    ok = 0
    for r in results:
        src = (r.get("resolved_from") or {}).get("input") or r.get("id")
        if r.get("ok"):
            ok += 1
            print(f"[OK]   {r['resolution']} {r['vcodec']} {r['duration']}s  "
                  f"{r['bytes'] / 1048576:.1f} MiB  [{r['quality_label']}]  {r['path']}")
            print(f"       from {src!r}")
        else:
            print(f"[FAIL] {src!r}  {r.get('error')}")
    print(f"\n{ok}/{total} downloaded. summary: {os.path.abspath(args.summary)}")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
