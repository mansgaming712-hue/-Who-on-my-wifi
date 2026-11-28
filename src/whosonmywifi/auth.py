"""Optional login for business mode: local accounts, sessions, login throttling and an audit log.

Home mode never uses any of this. Everything stays on this computer:

* ``users.json`` in the config dir holds user name, role and a password hash. Never the password.
* Hashes use scrypt from the standard library (N=2**15, r=8, p=1, 16-byte salt). If the optional ``argon2-cffi``
  package is installed, new hashes use argon2id instead. Both kinds keep verifying, so installing or removing the
  extra never locks anyone out.
* Sessions live in memory only, so restarting the dashboard signs everyone out.
* ``audit.log`` is one JSON object per line: who did what, when, from where. Passwords never go in it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .models import safe_text
from .store import config_dir

ROLES = ("admin", "viewer")
USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}")
MIN_PASSWORD = 10
MAX_PASSWORD = 1024  # hashing a megabyte of "password" on every login attempt would be a cheap way to load the CPU

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
SESSION_SECONDS = 12 * 3600
IDLE_SECONDS = 2 * 3600
MAX_FAILURES, FAILURE_WINDOW, LOCK_SECONDS = 5, 300, 300
MAX_TRACKED = 10_000  # sessions and failure records kept at most; old ones are dropped first
_HASH_SLOTS = threading.BoundedSemaphore(2)


class AuthError(ValueError):
    """A user-facing problem with an account (bad name, short password, unknown user...). ``key`` is an i18n key."""

    def __init__(self, key: str, **kw):
        super().__init__(key)
        self.key, self.kw = key, kw


# password hashing ---------------------------------------------------------------------------------------------


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii").rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s + "=" * (-len(s) % 4))


def _argon2():
    try:
        from argon2 import PasswordHasher  # optional extra: pip install "whos-on-my-wifi[argon2]"
    except ImportError:
        return None
    return PasswordHasher()


def hash_password(password: str) -> str:
    _check_password(password)
    ph = _argon2()
    if ph is not None:
        return ph.hash(password)  # "$argon2id$v=19$m=...,t=...,p=...$salt$hash"
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=64 * 1024 * 1024, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    if not password or len(password) > MAX_PASSWORD or not stored:
        return False
    if stored.startswith("$argon2"):
        ph = _argon2()
        if ph is None:
            return False  # made with argon2 but the extra was removed: reinstall it, or reset the password
        try:
            return bool(ph.verify(stored, password))
        except Exception:  # argon2 raises VerifyMismatchError / InvalidHash
            return False
    try:
        kind, n, r, p, salt, want = stored.split("$")
        if kind != "scrypt" or not (2**14 <= int(n) <= 2**17 and 1 <= int(r) <= 8 and 1 <= int(p) <= 4):
            return False
        got = hashlib.scrypt(
            password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), maxmem=256 * 1024 * 1024, dklen=len(_unb64(want))
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, _unb64(want))


# a real hash to check against when the user doesn't exist, so a wrong name takes as long as a wrong password
_DUMMY_HASH = ""


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if not _DUMMY_HASH:
        _DUMMY_HASH = hash_password(secrets.token_urlsafe(16))
    return _DUMMY_HASH


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AuthError("user_pw_short", n=MIN_PASSWORD)
    if len(password) > MAX_PASSWORD:
        raise AuthError("user_pw_long", n=MAX_PASSWORD)


def check_username(name: str) -> str:
    name = (name or "").strip().lower()
    if not USERNAME_RE.fullmatch(name):
        raise AuthError("user_bad_name")
    return name


# the users file -----------------------------------------------------------------------------------------------


def users_path() -> Path:
    return config_dir() / "users.json"


def _write_private(path: Path, text: str) -> None:
    """Atomic write; the temp file is created 0600 on Linux and macOS, so the hashes are never readable by others."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".users.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class UserStore:
    def __init__(self, path: Path | None = None):
        self.path = path or users_path()
        self.lock = threading.Lock()
        self.users: dict[str, dict] = {}
        self._mtime = 0.0
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            self.users, self._mtime = {}, 0.0
            return
        mtime = self.path.stat().st_mtime
        data = json.loads(self.path.read_text(encoding="utf-8"))  # a damaged file must stop login, not open it
        users = data.get("users") if isinstance(data, dict) else None
        if not isinstance(users, dict):
            raise ValueError(f"{self.path}: not a users file")
        loaded = {}
        for name, u in users.items():
            if isinstance(u, dict) and u.get("role") in ROLES and isinstance(u.get("hash"), str) and USERNAME_RE.fullmatch(name):
                loaded[name] = {
                    "role": u["role"],
                    "hash": u["hash"],
                    "created": u.get("created", 0),
                    "changed": u.get("changed", 0),
                }
        self.users, self._mtime = loaded, mtime

    def refresh(self) -> None:
        """Pick up changes made with `wifiwho users` while the dashboard runs. On a damaged file, nobody can log in."""
        with self.lock:
            try:
                mtime = self.path.stat().st_mtime if self.path.exists() else 0.0
                if mtime != self._mtime:
                    self._load()
            except (OSError, ValueError):
                self.users, self._mtime = {}, -1.0

    def role_of(self, name: str, since: float = 0.0) -> str:
        """The user's role, or "" if the account is gone or its password changed after ``since`` (old sessions end)."""
        u = self.users.get(name)
        if not u or (since and u.get("changed", 0) > since):
            return ""
        return u["role"]

    def save(self) -> None:
        _write_private(self.path, json.dumps({"version": 1, "users": self.users}, indent=2, sort_keys=True))

    def admins(self) -> list[str]:
        return sorted(n for n, u in self.users.items() if u["role"] == "admin")

    def add(self, name: str, password: str, role: str) -> str:
        name = check_username(name)
        if role not in ROLES:
            raise AuthError("user_bad_role")
        if name in self.users:
            raise AuthError("user_exists", name=name)
        now = int(time.time())
        self.users[name] = {"role": role, "hash": hash_password(password), "created": now, "changed": now}
        return name

    def set_password(self, name: str, password: str) -> None:
        name = check_username(name)
        if name not in self.users:
            raise AuthError("user_unknown", name=name)
        self.users[name]["hash"] = hash_password(password)
        self.users[name]["changed"] = time.time()

    def set_role(self, name: str, role: str) -> None:
        name = check_username(name)
        if name not in self.users:
            raise AuthError("user_unknown", name=name)
        if role not in ROLES:
            raise AuthError("user_bad_role")
        if self.users[name]["role"] == "admin" and role != "admin" and self.admins() == [name]:
            raise AuthError("user_last_admin")
        self.users[name]["role"] = role

    def remove(self, name: str) -> None:
        name = check_username(name)
        if name not in self.users:
            raise AuthError("user_unknown", name=name)
        if self.users[name]["role"] == "admin" and self.admins() == [name]:
            raise AuthError("user_last_admin")
        del self.users[name]

    def check(self, name: str, password: str) -> str | None:
        """The user's role if the name and password match, else None. Takes about as long either way."""
        try:
            name = check_username(name)
        except AuthError:
            name = ""
        u = self.users.get(name)
        # Each check holds ~32 MB for scrypt; two at a time keeps a flood of sign-in attempts from using up memory.
        with _HASH_SLOTS:
            ok = verify_password(password, u["hash"] if u else _dummy_hash())
        return u["role"] if (u and ok) else None


# sessions and throttling --------------------------------------------------------------------------------------


@dataclass
class Session:
    user: str
    role: str
    created: float
    seen: float


class Sessions:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = threading.Lock()
        self.items: dict[str, Session] = {}
        self.failures: dict[str, list[float]] = {}  # key: client address and user name

    def create(self, user: str, role: str) -> str:
        sid = secrets.token_urlsafe(32)  # new id on every login, so an old cookie can't be reused (session fixation)
        now = self.clock()
        with self.lock:
            if len(self.items) >= MAX_TRACKED:
                live = {
                    k: v for k, v in self.items.items() if now - v.created <= SESSION_SECONDS and now - v.seen <= IDLE_SECONDS
                }
                for k in sorted(live, key=lambda k: live[k].seen)[: max(0, len(live) - MAX_TRACKED + 1)]:
                    del live[k]
                self.items = live
            self.items[sid] = Session(user, role, now, now)
        return sid

    def get(self, sid: str) -> Session | None:
        if not sid:
            return None
        now = self.clock()
        with self.lock:
            s = self.items.get(sid)
            if s and (now - s.created > SESSION_SECONDS or now - s.seen > IDLE_SECONDS):
                del self.items[sid]
                return None
            if s:
                s.seen = now
            return s

    def end(self, sid: str) -> None:
        with self.lock:
            self.items.pop(sid, None)

    def end_user(self, user: str) -> None:
        with self.lock:
            for sid in [k for k, s in self.items.items() if s.user == user]:
                del self.items[sid]

    def locked(self, key: str) -> int:
        """Seconds left before ``key`` may try again, 0 if not locked."""
        now = self.clock()
        with self.lock:
            recent = [t for t in self.failures.get(key, []) if now - t < max(FAILURE_WINDOW, LOCK_SECONDS)]
            self.failures[key] = recent
            if len(recent) >= MAX_FAILURES:
                return max(1, int(recent[-1] + LOCK_SECONDS - now))
            return 0

    def failed(self, key: str) -> None:
        now = self.clock()
        with self.lock:
            if len(self.failures) >= MAX_TRACKED and key not in self.failures:
                keep = max(FAILURE_WINDOW, LOCK_SECONDS)
                self.failures = {k: v for k, v in self.failures.items() if v and now - v[-1] < keep}
                while len(self.failures) >= MAX_TRACKED:  # still full: forget the oldest
                    del self.failures[min(self.failures, key=lambda k: self.failures[k][-1])]
            self.failures.setdefault(key, []).append(now)

    def succeeded(self, key: str) -> None:
        with self.lock:
            self.failures.pop(key, None)


# audit log ----------------------------------------------------------------------------------------------------


def audit_path() -> Path:
    return config_dir() / "audit.log"


_audit_lock = threading.Lock()


def audit(event: str, user: str = "", client: str = "", **detail) -> None:
    """Append one line. A failure to write is reported once on stderr and never stops the action itself."""
    rec = {
        "at": round(time.time(), 3),
        "event": safe_text(event, 40),
        "user": safe_text(user, 40),
        "client": safe_text(client, 64),
    }
    for k, v in detail.items():
        rec[safe_text(k, 30)] = safe_text(v, 120) if isinstance(v, str) else v
    path = audit_path()
    try:
        with _audit_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            new = not path.exists()
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if new and os.name == "posix":
                os.chmod(path, 0o600)
    except OSError as exc:
        import sys

        print(f"[audit log not written: {exc}]", file=sys.stderr)


def read_audit(limit: int = 200) -> list[dict]:
    path = audit_path()
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
    return out[-limit:]
