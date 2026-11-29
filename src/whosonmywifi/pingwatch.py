"""Live ping to a few well-known internet services, for the dashboard's Path view.

Each sample is the time it takes to open a TCP connection to port 443 of the service (the SYN, SYN-ACK round trip).
That needs no admin rights and no ping program, still works where ICMP is blocked, and sends no data: the
connection is closed as soon as it opens. The name lookup is done first and is not part of the time.

Only the fixed list in ``TARGETS`` is ever contacted; there is no way to add a host or an address. A round runs only
when the dashboard asks for one (while live ping is switched on in the Path view), at most once every ``GAP`` seconds.
Nothing is estimated: a try that fails or times out is counted as lost, and a service with no answer at all is
shown as unavailable."""

from __future__ import annotations

import socket
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Callable, Collection, Sequence

PORT = 443
TIMEOUT = 2.0  # seconds for one connection attempt
GAP = 1.0  # at most one round per second, however many browser tabs ask
WINDOW = 60  # samples kept per service
RESOLVE_TTL = 60.0  # a looked-up address is reused for this long, so a round is not 8 DNS queries
GROUPS = ("main", "more")


@dataclass(frozen=True)
class Target:
    key: str
    name: str
    host: str
    group: str  # "main" is shown open, "more" folded away until asked for
    mark: str  # short monogram shown in a neutral badge (brand logos need each company's permission)


TARGETS: tuple[Target, ...] = (
    Target("cloudflare", "Cloudflare", "one.one.one.one", "main", "CF"),
    Target("google", "Google", "dns.google", "main", "G"),
    Target("microsoft", "Microsoft", "www.microsoft.com", "main", "MS"),
    Target("quad9", "Quad9", "dns.quad9.net", "more", "Q9"),
    Target("opendns", "OpenDNS", "doh.opendns.com", "more", "OD"),
    Target("aws", "Amazon Web Services", "aws.amazon.com", "more", "AWS"),
    Target("akamai", "Akamai", "www.akamai.com", "more", "AK"),
    Target("github", "GitHub", "github.com", "more", "GH"),
)

Probe = Callable[[str], "float | None"]


def stats(samples: Sequence[float | None]) -> dict:
    """Summary of one service's samples (None = lost). Jitter is the mean change between consecutive answers."""
    ok = [s for s in samples if s is not None]
    sent = len(samples)
    out: dict = {
        "sent": sent,
        "lost": sent - len(ok),
        "loss_pct": round(100.0 * (sent - len(ok)) / sent, 1) if sent else None,
        "last": samples[-1] if samples else None,
        "min": None,
        "avg": None,
        "max": None,
        "jitter": None,
    }
    if ok:
        out.update(min=round(min(ok), 1), avg=round(sum(ok) / len(ok), 1), max=round(max(ok), 1))
    if len(ok) >= 2:
        out["jitter"] = round(sum(abs(b - a) for a, b in zip(ok, ok[1:])) / (len(ok) - 1), 1)
    return out


class Prober:
    """Times one TCP connect to port 443. Addresses are looked up once a minute and never leave this object."""

    def __init__(
        self,
        port: int = PORT,
        timeout: float = TIMEOUT,
        resolve: Callable = socket.getaddrinfo,
        connect: Callable = socket.create_connection,
        clock: Callable[[], float] = time.perf_counter,
        now: Callable[[], float] = time.monotonic,
    ):
        self.port, self.timeout = port, timeout
        self._resolve, self._connect, self._clock, self._now = resolve, connect, clock, now
        self._addrs: dict[str, tuple[float, list[tuple]]] = {}
        self._lock = threading.Lock()

    def _lookup(self, host: str) -> list[tuple]:
        with self._lock:
            hit = self._addrs.get(host)
        if hit and self._now() - hit[0] < RESOLVE_TTL:
            return hit[1]
        try:
            infos = self._resolve(host, self.port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            return []
        addrs = [tuple(i[4][:2]) for i in infos if i and len(i) > 4 and isinstance(i[4], tuple)][:2]
        with self._lock:
            self._addrs[host] = (self._now(), addrs)
        return addrs

    def __call__(self, host: str) -> float | None:
        for addr in self._lookup(host):
            try:
                t0 = self._clock()
                sock = self._connect(addr, timeout=self.timeout)
                took = self._clock() - t0
            except OSError:
                continue
            try:
                sock.close()
            except OSError:
                pass
            if took >= 0:
                return round(took * 1000.0, 2)
        with self._lock:  # no answer: look the name up again next time
            self._addrs.pop(host, None)
        return None


class PingWatch:
    """Keeps the last ``window`` samples per service. ``tick()`` runs one round; ``snapshot()`` is what the API sends."""

    def __init__(
        self,
        probe: Probe | None = None,
        targets: Sequence[Target] = TARGETS,
        window: int = WINDOW,
        gap: float = GAP,
        timeout: float = TIMEOUT,
        demo: bool = False,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.targets = tuple(targets)
        self.probe: Probe = probe or Prober(timeout=timeout)
        self.window, self.gap, self.timeout, self.demo = window, gap, timeout, demo
        self._clock = clock
        self.series: dict[str, deque] = {t.key: deque(maxlen=window) for t in self.targets}
        self._round = threading.Lock()
        self._last = float("-inf")
        self._pool: ThreadPoolExecutor | None = None
        self._pending: dict[str, Future] = {}

    def idle_for(self) -> float:
        return self._clock() - self._last

    def record(self, key: str, value: float | None) -> None:
        self.series[key].append(value)

    def tick(self, groups: Collection[str] = ("main",)) -> bool:
        """Probe the services in ``groups`` once. False (nothing sent) when a round is running or the last was too recent."""
        if not self._round.acquire(blocking=False):
            return False
        try:
            if self._clock() - self._last < self.gap:
                return False
            self._last = self._clock()
            todo = [t for t in self.targets if t.group in groups]
            if not todo:
                return False
            if self._pool is None:
                self._pool = ThreadPoolExecutor(max_workers=len(self.targets), thread_name_prefix="pingwatch")
            sent: dict[str, Future] = {}
            for t in todo:
                old = self._pending.get(t.key)
                if old is not None and not old.done():
                    continue  # still stuck from last time (a slow name lookup): counted as lost, not stacked up
                sent[t.key] = self._pending[t.key] = self._pool.submit(self.probe, t.host)
            if sent:
                wait(list(sent.values()), timeout=self.timeout + 1.0)
            for t in todo:
                f = sent.get(t.key)
                value = None
                if f is not None and f.done() and f.exception() is None:
                    r = f.result()
                    value = float(r) if isinstance(r, (int, float)) and r >= 0 else None
                self.record(t.key, value)
            return True
        finally:
            self._round.release()

    def snapshot(self) -> dict:
        rows = []
        for t in self.targets:
            samples = list(self.series[t.key])
            rows.append(dict(stats(samples), key=t.key, name=t.name, host=t.host, group=t.group, mark=t.mark, series=samples))
        return {"method": "tcp", "port": PORT, "window": self.window, "gap": self.gap, "demo": self.demo, "targets": rows}
