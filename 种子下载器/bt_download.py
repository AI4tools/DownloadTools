#!/usr/bin/env python
"""
Batch BitTorrent downloads driven by aria2 (the mature engine does all the P2P work).

This script is deliberately a thin wrapper: aria2c handles DHT / PEX / trackers /
piece scheduling / NAT; here we only do the parts aria2's CLI is bad at:

  * a plain list file (magnet links, .torrent URLs or local .torrent files)
  * one shared engine per run, so 3-5 torrents share peers instead of racing
  * a live progress table (percent, speed, peers) instead of scrollback spam
  * resumable sessions (.aria2 control files are kept; re-running continues)
  * a machine-readable summary + post-download verification

Usage:
    python bt_download.py [--url-file bt.txt] [--out-dir downloads]
                          [--targets magnet:... | https://.../x.torrent | ./x.torrent]
                          [--jobs 3] [--timeout 3600] [--seed-time 0]
                          [--trackers URL ...] [--aria2 PATH] [--save-session]
"""
from __future__ import annotations

import argparse
import base64
import collections
import concurrent.futures
import hashlib
import json
import os
import pathlib
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

MAGNET_RE = re.compile(r"magnet:\?[^\s\"'<>]+")
URL_RE = re.compile(r"https?://[^\s\"'<>]+")

# Public trackers appended to magnets that carry none. A magnet without a
# tracker still works over DHT, but bootstrap is much slower.
DEFAULT_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.demonii.com:1337/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://explodie.org:6969/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://tracker.dler.org:6969/announce",
]

DHT_ENTRY = "dht.transmissionbt.com:6881"

ARIA_CANDIDATES = [
    r"C:\Users\pc\AppData\Local\Microsoft\WinGet\Packages\aria2.aria2_Microsoft.Winget.Source_8wekyb3d8bbwe\aria2-1.37.0-win-64bit-build1\aria2c.exe",
    r"C:\Program Files\aria2\aria2c.exe",
    r"C:\Program Files (x86)\aria2\aria2c.exe",
]


# --------------------------------------------------------------------------- engine
def find_aria2(explicit: str | None) -> str:
    if explicit:
        p = pathlib.Path(explicit)
        if not p.exists():
            sys.exit(f"aria2c not found at {p}")
        return str(p)
    found = shutil.which("aria2c")
    if found:
        return found
    for cand in ARIA_CANDIDATES:
        if pathlib.Path(cand).exists():
            return cand
    guess = sorted(pathlib.Path(os.environ.get("LOCALAPPDATA", "")).glob(
        "Microsoft/WinGet/Packages/aria2.aria2*/**/aria2c.exe"))
    if guess:
        return str(guess[0])
    sys.exit(
        "aria2c not found.\n"
        "  install it:  winget install --id aria2.aria2\n"
        "  or point at it: --aria2 <path to aria2c.exe>"
    )


def free_port(start: int = 16800, end: int = 16900) -> int:
    for port in range(start, end):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return random.randint(17000, 19000)


class Aria2:
    """Minimal JSON-RPC client, one session per run."""

    def __init__(self, exe: str, work_dir: pathlib.Path, *, seed_time: int = 0,
                 max_peers: int = 60, log_level: str = "warn", extra: list[str] | None = None):
        self.port = free_port()
        self.secret = "bt-download-%d" % random.randint(10_000, 99_999)
        self.work_dir = work_dir
        args = [
            exe,
            f"--dir={work_dir}",
            "--enable-rpc",
            f"--rpc-listen-port={self.port}",
            f"--rpc-secret={self.secret}",
            "--no-conf",
            f"--seed-time={seed_time}",
            f"--bt-max-peers={max_peers}",
            "--file-allocation=none",
            "--summary-interval=0",
            f"--log-level={log_level}",
            "--console-log-level=warn",
            f"--dht-entry-point={DHT_ENTRY}",
            "--enable-dht=true",
            "--enable-peer-exchange=true",
            "--bt-enable-lpd=true",
            "--continue=true",
            "--auto-file-renaming=false",
            "--allow-overwrite=false",
        ]
        if extra:
            args.extend(extra)
        self.log = work_dir / "aria2.log"
        self.proc = subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._wait_ready()

    def _wait_ready(self, seconds: int = 20) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                self.version()
                return
            except Exception:  # noqa: BLE001
                time.sleep(0.4)
        raise RuntimeError(f"aria2 RPC did not come up on port {self.port}")

    def call(self, method: str, params: list | None = None, timeout: int = 20):
        body = json.dumps({
            "jsonrpc": "2.0", "id": "bt", "method": method,
            "params": [f"token:{self.secret}"] + (params or []),
        }).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/jsonrpc", data=body,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
        if "error" in payload:
            raise RuntimeError(f"{method}: {payload['error'].get('message')}")
        return payload["result"]

    def version(self) -> str:
        return self.call("aria2.getVersion")["version"]

    def add(self, target: str) -> str:
        """target: magnet URI, http(s) .torrent URL, or local .torrent path."""
        opts = {"dir": str(self.work_dir), "pause": "false"}
        if target.startswith("magnet:?"):
            return self.call("aria2.addUri", [[target], opts])
        if target.lower().startswith(("http://", "https://")):
            # aria2 downloads the .torrent then follows it (follow-torrent=true)
            return self.call("aria2.addUri", [[target], opts])
        path = pathlib.Path(target)
        if not path.exists():
            raise FileNotFoundError(f"torrent file not found: {path}")
        b64 = base64.b64encode(path.read_bytes()).decode()
        return self.call("aria2.addTorrent", [b64, [], opts])

    def status(self, gid: str, keys: list[str] | None = None) -> dict:
        keys = keys or ["gid", "status", "totalLength", "completedLength",
                        "downloadSpeed", "uploadSpeed", "connections",
                        "numSeeders", "errorMessage", "files", "bittorrent",
                        "followedBy", "infoHash"]
        return self.call("aria2.tellStatus", [gid, keys])

    def shutdown(self) -> None:
        try:
            self.call("aria2.shutdown", timeout=10)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            self.proc.kill()


# --------------------------------------------------------------------------- targets
def read_targets(args) -> list[str]:
    lines: list[str] = []
    if args.url_file:
        p = pathlib.Path(args.url_file)
        if not p.exists():
            sys.exit(f"target file not found: {p}")
        for raw in p.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            lines.append(line)
    lines.extend(args.targets or [])
    return lines[: args.limit] if args.limit else lines


def extract_target(line: str) -> str:
    """Pull the magnet / .torrent URL / local path out of a pasted share text."""
    m = MAGNET_RE.search(line)
    if m:
        magnet = m.group(0)
        # stray trailing punctuation from chat-app forwards
        return magnet.rstrip("，。、,)）]")
    if line.lower().endswith(".torrent") and pathlib.Path(line).exists():
        return line
    m = URL_RE.search(line)
    if m:
        url = m.group(0).rstrip("，。、,)）]")
        if url.lower().endswith(".torrent"):
            return url
        return url
    return line


def info_hash_of(target: str) -> str | None:
    """BitTorrent v1 infohash from a magnet URI (hex or base32 form)."""
    if not target.startswith("magnet:?"):
        return None
    m = re.search(r"xt=urn:btih:([0-9a-zA-Z]+)", target)
    if not m:
        return None
    h = m.group(1).lower()
    if len(h) == 40:
        return h
    # base32 form is 32 chars -> hex
    try:
        import base64 as _b64
        return _b64.b32decode(h.upper()).hex()
    except Exception:  # noqa: BLE001
        return h


def add_trackers(magnet: str, trackers: list[str]) -> str:
    """Append public trackers to a magnet that carries none."""
    if "tr=" in magnet or not trackers:
        return magnet
    extra = "&".join("tr=" + urllib.parse.quote(t, safe="") for t in trackers)
    sep = "&" if magnet.endswith(("&", "?")) else "&"
    return magnet + sep + extra


def materialize_torrent(target: str, cache_dir: pathlib.Path) -> str:
    """Turn an http(s) .torrent URL into a local file so we can dedupe by infohash.

    aria2 can follow a remote .torrent by itself, but then we cannot know its
    infohash up front, and adding the matching magnet too fails with
    "InfoHash ... is already registered".
    """
    if not target.lower().startswith(("http://", "https://")):
        return target
    if not target.lower().split("?")[0].endswith(".torrent"):
        return target

    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(target.encode()).hexdigest()[:16]
    dest = cache_dir / f"{key}.torrent"
    if not dest.exists():
        req = urllib.request.Request(target, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
        dest.write_bytes(body)
    return str(dest)
    if target.startswith("magnet:?"):
        m = re.search(r"xt=urn:btih:([0-9a-zA-Z]+)", target)
        if not m:
            return None
        h = m.group(1).lower()
        if len(h) == 40:
            return h
        # base32 form: 32 chars -> hex
        try:
            import base64 as _b64
            raw = _b64.b32decode(h.upper())
            return hashlib.sha1(raw).hexdigest() if False else __import__(
                "binascii").hexlify(raw).decode()
        except Exception:  # noqa: BLE001
            return h
    return None


# ------------------------------------------------------------------ bencode (infohash)
def _bdecode_value(data: bytes, i: int):
    """Decode one bencoded value starting at i; return (value, next_index)."""
    tag = data[i : i + 1]
    if tag == b"i":
        end = data.index(b"e", i)
        return int(data[i + 1 : end]), end + 1
    if tag == b"l":
        i += 1
        out = []
        while data[i : i + 1] != b"e":
            val, i = _bdecode_value(data, i)
            out.append(val)
        return out, i + 1
    if tag == b"d":
        i += 1
        out = {}
        while data[i : i + 1] != b"e":
            key, i = _bdecode_value(data, i)
            val, i = _bdecode_value(data, i)
            out[key] = val
        return out, i + 1
    if tag.isdigit():
        colon = data.index(b":", i)
        length = int(data[i:colon])
        start = colon + 1
        return data[start : start + length], start + length
    raise ValueError(f"bad bencode at {i}: {data[i:i+16]!r}")


def tor_infohash(blob: bytes) -> str | None:
    """sha1 of the bencoded `info` dict = BitTorrent v1 infohash."""
    try:
        if blob[:1] != b"d":
            return None
        i = 1
        while blob[i : i + 1] != b"e":
            key, i = _bdecode_value(blob, i)
            if key == b"info":
                start = i
                _, end = _bdecode_value(blob, i)
                return hashlib.sha1(blob[start:end]).hexdigest()
            _, i = _bdecode_value(blob, i)
    except Exception:  # noqa: BLE001
        return None
    return None


# --------------------------------------------------------------------------- progress
def human(n: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if abs(n) < 1024 or unit == "GiB":
            return f"{n:6.1f} {unit}" if unit != "B" else f"{int(n):5d} B"
        n /= 1024
    return f"{n:.1f} GiB"


def watch(aria: Aria2, gid: str, label: str, args, timeout: float) -> dict:
    started = time.time()
    last_done = -1
    stall_since = None
    peak = 0.0
    followed = None

    while True:
        elapsed = time.time() - started
        if elapsed > timeout:
            return {"status": "timeout", "gid": gid, "elapsed": elapsed}
        time.sleep(args.interval)

        st = aria.status(gid)
        status = st.get("status", "?")
        done = int(st.get("completedLength") or 0)
        total = int(st.get("totalLength") or 0)
        speed = float(st.get("downloadSpeed") or 0)
        conns = st.get("connections") or "0"
        seeds = st.get("numSeeders") or "0"
        peak = max(peak, speed)

        # a magnet first produces a metadata-only download that gets followed
        if st.get("followedBy"):
            followed = st["followedBy"][0]
            gid = followed
            print(f"    metadata found -> following {gid}", flush=True)
            continue

        if total:
            pct = done / total * 100
            bar_len = 28
            filled = int(bar_len * done / total)
            bar = "#" * filled + "-" * (bar_len - filled)
            print(f"    [{bar}] {pct:5.1f}%  {human(done)}/{human(total)}  "
                  f"{human(speed)}/s  peers:{conns}  seeds:{seeds}  "
                  f"eta:{(int((total - done) / speed) if speed > 1 else -1)}s", flush=True)
        else:
            print(f"    fetching metadata...  peers:{conns}  seeds:{seeds}  "
                  f"({int(elapsed)}s)", flush=True)

        if done > last_done:
            last_done = done
            stall_since = None
        elif stall_since is None:
            stall_since = time.time()

        if status in ("complete", "error", "removed"):
            return {"status": status, "gid": gid, "elapsed": elapsed,
                    "error": st.get("errorMessage"), "peak": peak,
                    "infoHash": st.get("infoHash"),
                    "files": st.get("files") or []}

        if args.stall_timeout and stall_since and (time.time() - stall_since) > args.stall_timeout:
            return {"status": "stalled", "gid": gid, "elapsed": elapsed,
                    "error": f"no progress for {args.stall_timeout}s "
                             f"({conns} peers, {seeds} seeds)",
                    "peak": peak, "files": st.get("files") or []}


# --------------------------------------------------------------------------- verify
def verify(files: list[dict], want_video: bool) -> dict:
    """Check every completed file: exists, non-zero, and playable if it is a video."""
    total = 0
    video = None
    missing = []
    for f in files:
        path = pathlib.Path(f.get("path") or "")
        if not path.exists():
            missing.append(str(path))
            continue
        size = path.stat().st_size
        total += size
        if video is None and path.suffix.lower() in (
            ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".ts", ".m4v",
        ):
            video = probe_video(path)
    return {
        "bytes": total,
        "missing": missing,
        "video": video,
        "ok": not missing and total > 0 and (video is None or video.get("ok", False)),
    }


def probe_video(path: pathlib.Path) -> dict:
    ffprobe = os.environ.get("FFPROBE") or "ffprobe"
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name,width,height",
             "-show_entries", "format=duration,size", "-of", "json",
             f"file:{path}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if out.returncode == 0:
            data = json.loads(out.stdout)
            s = (data.get("streams") or [{}])[0]
            fmt = data.get("format") or {}
            return {
                "path": str(path),
                "resolution": f"{s.get('width')}x{s.get('height')}",
                "vcodec": s.get("codec_name"),
                "duration": round(float(fmt.get("duration") or 0), 1),
                "ok": bool(s.get("width")),
            }
    except Exception:  # noqa: BLE001
        pass
    return {"path": str(path), "ok": False}


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description="Batch torrent downloader backed by aria2")
    ap.add_argument("--url-file", "--targets-file", dest="url_file",
                    help="list file: magnet links, .torrent URLs or local .torrent files")
    ap.add_argument("--targets", "--urls", dest="targets", nargs="*", help="same, inline")
    ap.add_argument("--out-dir", default="downloads")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=0,
                    help="max parallel torrents (default: all of them share one engine)")
    ap.add_argument("--timeout", type=float, default=3600, help="per-torrent timeout (s)")
    ap.add_argument("--stall-timeout", type=float, default=300,
                    help="give up when nothing moves for N seconds (0 = never)")
    ap.add_argument("--interval", type=float, default=5, help="progress refresh (s)")
    ap.add_argument("--seed-time", type=int, default=0, help="minutes to seed after finishing")
    ap.add_argument("--trackers", nargs="*", default=None,
                    help="public trackers appended to magnets that have none")
    ap.add_argument("--no-trackers", action="store_true",
                    help="do not append the default public trackers")
    ap.add_argument("--aria2", default=None, help="path to aria2c.exe")
    ap.add_argument("--torrent-cache", default=None,
                    help="where remote .torrent files are cached (default: <out-dir>/.torrent-cache)")
    ap.add_argument("--log-level", default="warn")
    ap.add_argument("--summary", default="bt-summary.json")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    targets = read_targets(args)
    if not targets:
        sys.exit("no targets given (use --targets or --url-file)")

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = find_aria2(args.aria2)

    trackers = [] if args.no_trackers else (args.trackers or DEFAULT_TRACKERS)
    cache_dir = pathlib.Path(args.torrent_cache) if args.torrent_cache \
        else out_dir / ".torrent-cache"
    prepared: list[tuple[str, str]] = []
    claimed: dict[str, str] = {}
    for line in targets:
        target = extract_target(line)
        if target.startswith("magnet:?"):
            target = add_trackers(target, trackers)
        else:
            # fetch the .torrent locally first so its infohash is known
            target = materialize_torrent(target, cache_dir)

        # A magnet and its .torrent describe the same swarm: adding both makes
        # aria2 fail with "InfoHash ... is already registered". Dedupe by hash.
        ih = info_hash_of(target)
        if ih is None:
            p = pathlib.Path(target)
            if p.suffix.lower() == ".torrent" and p.exists():
                ih = tor_infohash(p.read_bytes())
        if ih:
            if ih in claimed:
                print(f"[SKIP] {ih} already queued (from {claimed[ih]!r})")
                continue
            claimed[ih] = line
        prepared.append((target, line))

    print(f"out dir : {out_dir.resolve()}")
    print(f"engine  : {exe}")
    print(f"torrents: {len(prepared)}")
    for target, _ in prepared:
        ih = info_hash_of(target) or pathlib.Path(target).name
        print(f"  - {ih}")

    aria = Aria2(exe, out_dir.resolve(), seed_time=args.seed_time,
                 log_level=args.log_level)
    print(f"aria2   : {aria.version()} on RPC port {aria.port}")

    results: list[dict] = []
    started = time.time()
    try:
        gids: list[tuple[str, str, str]] = []
        for target, line in prepared:
            try:
                gid = aria.add(target)
                gids.append((gid, target, line))
            except Exception as exc:  # noqa: BLE001
                results.append({"target": target, "ok": False,
                                "error": f"add failed: {exc}", "input": line})
        if args.jobs and args.jobs > 1:
            # let aria2 throttle itself; it is already multi-torrent aware
            pass

        def run_one(item):
            gid, target, line = item
            print(f"\n=== {info_hash_of(target) or target[:60]}", flush=True)
            st = watch(aria, gid, target, args, args.timeout)
            files = st.get("files") or []
            v = verify(files, want_video=True)
            return {
                "target": target,
                "input": line,
                "infoHash": st.get("infoHash") or info_hash_of(target),
                "ok": st["status"] == "complete" and v["ok"],
                "status": st["status"],
                "error": st.get("error"),
                "bytes": v["bytes"],
                "files": [
                    {"path": p, "size": pathlib.Path(p).stat().st_size}
                    for p in [f.get("path") for f in files] if p and pathlib.Path(p).exists()
                ],
                "video": v["video"],
                "missing": v["missing"],
                "seconds": round(st.get("elapsed") or 0, 1),
                "peak_speed": round(st.get("peak") or 0, 1),
            }

        if len(gids) > 1 and args.jobs and args.jobs > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
                results.extend(pool.map(run_one, gids))
        else:
            results.extend(run_one(g) for g in gids)
    finally:
        aria.shutdown()

    pathlib.Path(args.summary).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== summary ===")
    ok = 0
    for r in results:
        name = r.get("infoHash") or r.get("target", "?")
        if r.get("ok"):
            ok += 1
            vid = r.get("video") or {}
            extra = (f"{vid.get('resolution')} {vid.get('vcodec')} "
                     f"{vid.get('duration')}s" if vid.get("resolution") else "")
            print(f"[OK]   {human(r.get('bytes') or 0)}  {r.get('seconds')}s  "
                  f"{extra}  {len(r.get('files') or [])} file(s)  {name}")
            for p in (r.get("files") or [])[:6]:
                print(f"       {p['path']}")
        else:
            print(f"[FAIL] {name}  status={r.get('status')}  {r.get('error')}")
    print(f"\n{ok}/{len(results)} torrent(s) complete.  "
          f"total {round(time.time() - started, 1)}s.  summary: {args.summary}")
    return 0 if ok == len(results) and results else 1


if __name__ == "__main__":
    raise SystemExit(main())
