"""Internet speed test with a local history. Standard library only.

Talks to one server, only when you run ``wifiwho speedtest``: Cloudflare's public speed test endpoints
(``/__down`` and ``/__up`` on speed.cloudflare.com). Set ``WHOSONMYWIFI_SPEEDTEST_URL`` to use another server
with the same two endpoints. Nothing about your devices is sent. Results are saved next to state.json so you
can show your ISP the history.

Every number here is measured. If a part of the test fails, it raises instead of guessing.
"""

from __future__ import annotations

import json
import os
import statistics
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__
from .store import config_dir

DEFAULT_SERVER = "https://speed.cloudflare.com"
HISTORY_MAX = 200
CHUNK = 64 * 1024
SPARK = "▁▂▃▄▅▆▇█"


def server() -> str:
    return os.environ.get("WHOSONMYWIFI_SPEEDTEST_URL", DEFAULT_SERVER).rstrip("/")


def server_name(base: str) -> str:
    return urllib.parse.urlparse(base).netloc or base


def _request(url: str, data: bytes | None = None, timeout: float = 15.0):
    if not url.startswith(("https://", "http://")):
        raise ValueError("speed test server must be an http(s) address")
    req = urllib.request.Request(url, data=data, headers={"User-Agent": f"whos-on-my-wifi/{__version__}"})  # noqa: S310
    if data is not None:
        req.add_header("Content-Type", "application/octet-stream")
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - fixed http(s) server, user-chosen


def measure_ping(base: str, tries: int = 5) -> float:
    """Median time in ms for a zero-byte request (includes HTTP overhead, like most web speed tests)."""
    times = []
    for _ in range(tries):
        start = time.perf_counter()
        with _request(f"{base}/__down?bytes=0") as r:
            r.read()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def measure_download(base: str, seconds: float = 6.0, size: int = 25_000_000) -> float:
    """Download for about ``seconds``; returns bits per second."""
    total, start = 0, time.perf_counter()
    deadline = start + seconds
    while time.perf_counter() < deadline:
        with _request(f"{base}/__down?bytes={size}") as r:
            while True:
                buf = r.read(CHUNK)
                if not buf:
                    break
                total += len(buf)
                if time.perf_counter() >= deadline:
                    break
    elapsed = time.perf_counter() - start
    if total == 0 or elapsed <= 0:
        raise RuntimeError("no data downloaded")
    return total * 8 / elapsed


def measure_upload(base: str, seconds: float = 4.0, size: int = 2_000_000) -> float:
    """Upload ``size``-byte blobs for about ``seconds``; returns bits per second."""
    payload = os.urandom(size)
    total, start = 0, time.perf_counter()
    deadline = start + seconds
    while True:
        with _request(f"{base}/__up", data=payload) as r:
            r.read()
        total += size
        if time.perf_counter() >= deadline:
            break
    elapsed = time.perf_counter() - start
    return total * 8 / elapsed


def run(base: str | None = None, seconds: float = 6.0) -> dict:
    base = base or server()
    ping = measure_ping(base)
    down = measure_download(base, seconds=seconds)
    up = measure_upload(base, seconds=max(1.0, seconds * 2 / 3))
    return {"time": time.time(), "down_bps": down, "up_bps": up, "ping_ms": round(ping, 1), "server": server_name(base)}


# History --------------------------------------------------------------------


def history_path() -> Path:
    return config_dir() / "speedtest.json"


def load_history(path: Path | None = None) -> list[dict]:
    try:
        data = json.loads((path or history_path()).read_text(encoding="utf-8"))
        return [r for r in data if isinstance(r, dict) and "down_bps" in r] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def save_result(result: dict, path: Path | None = None) -> list[dict]:
    path = path or history_path()
    rows = (load_history(path) + [result])[-HISTORY_MAX:]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".speedtest.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
    os.replace(tmp, path)
    return rows


def sparkline(values: list[float]) -> str:
    if not values:
        return ""
    lo, hi = min(values), max(values)
    if hi == lo:
        return SPARK[len(SPARK) // 2] * len(values)
    return "".join(SPARK[round((v - lo) / (hi - lo) * (len(SPARK) - 1))] for v in values)


def fmt_mbps(bps: float | None) -> str:
    if bps is None:
        return "-"
    return f"{bps / 1_000_000:.1f} Mbps"
