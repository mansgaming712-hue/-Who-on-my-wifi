"""Local state: your labeled ("known") devices and when each device was first seen.

Everything stays on your machine, in a small JSON file:
  Linux:   ~/.config/whos-on-my-wifi/state.json
  macOS:   ~/Library/Application Support/whos-on-my-wifi/state.json
  Windows: %APPDATA%\\whos-on-my-wifi\\state.json
Set WHOSONMYWIFI_HOME to use another folder.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path


def config_dir() -> Path:
    env = os.environ.get("WHOSONMYWIFI_HOME")
    if env:
        return Path(env)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "whos-on-my-wifi"


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or (config_dir() / "state.json")
        self.data: dict = {"known": {}, "seen": {}}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data["known"] = dict(raw.get("known") or {})
                self.data["seen"] = dict(raw.get("seen") or {})
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".state.")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, sort_keys=True)
        os.replace(tmp, self.path)

    # Known devices -----------------------------------------------------
    @property
    def known(self) -> dict[str, str]:
        return self.data["known"]

    def label_for(self, mac: str) -> str:
        return self.known.get(mac.lower(), "")

    def add_known(self, mac: str, name: str) -> None:
        self.known[mac.lower()] = name

    def remove_known(self, mac: str) -> bool:
        return self.known.pop(mac.lower(), None) is not None

    # Seen history ------------------------------------------------------
    def mark_seen(self, network: str, mac: str, now: float | None = None) -> tuple[float, bool]:
        """Record a sighting. Returns (first_seen, is_new_for_this_network)."""
        now = now or time.time()
        nets = self.data["seen"].setdefault(network, {})
        entry = nets.get(mac.lower())
        if entry is None:
            nets[mac.lower()] = {"first": now, "last": now}
            # The very first scan of a network shouldn't call everything "new".
            return now, self._network_scanned_before(network)
        entry["last"] = now
        return float(entry.get("first", now)), False

    def _network_scanned_before(self, network: str) -> bool:
        return bool(self.data.setdefault("scanned", {}).get(network))

    def finish_scan(self, network: str, now: float | None = None) -> None:
        self.data.setdefault("scanned", {})[network] = now or time.time()
