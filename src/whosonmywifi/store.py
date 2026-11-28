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

from .models import safe_text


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
        self.data: dict = {"known": {}, "seen": {}, "rooms": {}}
        self._load()

    def _load(self) -> None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return  # first run, or not readable: start empty
        try:
            raw = json.loads(text)
            known, seen, rooms = raw.get("known") or {}, raw.get("seen") or {}, raw.get("rooms") or {}
            if not isinstance(known, dict) or not isinstance(seen, dict) or not isinstance(rooms, dict):
                raise ValueError("unexpected layout")
            self.data["known"] = {str(k): str(v) for k, v in known.items()}
            self.data["seen"] = dict(seen)
            # The file is hand-editable: room names are cleaned like the ones typed in the dashboard.
            self.data["rooms"] = {str(k): safe_text(v, 40) for k, v in rooms.items() if safe_text(v, 40)}
            if "scanned" in raw and isinstance(raw["scanned"], dict):
                self.data["scanned"] = {str(k): float(v) for k, v in raw["scanned"].items() if isinstance(v, (int, float))}
        except (ValueError, AttributeError, TypeError):
            # Keep a damaged file instead of overwriting it on the next save, so no labels are lost silently.
            backup = self.path.with_name(f"{self.path.name}.damaged-{int(time.time())}")
            try:
                os.replace(self.path, backup)
                print(f"[state file was damaged, kept a copy at {backup}]", file=sys.stderr)
            except OSError:
                pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".state.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, sort_keys=True)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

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

    # Rooms (kos / boarding-house preset) ------------------------------
    @property
    def rooms(self) -> dict[str, str]:
        """MAC -> room name. A room can have several devices."""
        return self.data.setdefault("rooms", {})

    def room_for(self, mac: str) -> str:
        return self.rooms.get(mac.lower(), "")

    def set_room(self, mac: str, room: str) -> None:
        if room:
            self.rooms[mac.lower()] = room
        else:
            self.rooms.pop(mac.lower(), None)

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

    def last_seen(self, network: str, mac: str) -> float | None:
        entry = self.data["seen"].get(network, {}).get(mac.lower())
        return float(entry["last"]) if entry and "last" in entry else None

    def previous_scan(self, network: str) -> float | None:
        when = self.data.get("scanned", {}).get(network)
        return float(when) if when else None

    def seen_at(self, network: str, when: float, tolerance: float = 1.0) -> list[str]:
        """MACs whose last sighting was the scan at ``when``."""
        return [mac for mac, e in self.data["seen"].get(network, {}).items() if abs(float(e.get("last", 0)) - when) <= tolerance]
