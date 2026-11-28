"""Business mode: local accounts, password hashing, sessions, login throttling, roles, audit log."""

from __future__ import annotations

import http.client
import io
import json
import os
import sys
import threading
import time

import pytest

from whosonmywifi import auth, cli
from whosonmywifi.auth import AuthError, Sessions, UserStore, hash_password, verify_password
from whosonmywifi.demo import demo_result
from whosonmywifi.store import Store

PW = "correct horse battery"


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch):
    monkeypatch.setattr(auth, "SCRYPT_N", 2**14)  # the lowest cost verify_password accepts; keeps the suite quick


# hashing ------------------------------------------------------------------------------------------------------


def test_scrypt_hash_roundtrip_and_format():
    h = hash_password(PW)
    assert h.startswith("scrypt$16384$8$1$") and PW not in h
    assert verify_password(PW, h)
    assert not verify_password(PW + "x", h)
    assert hash_password(PW) != h  # random salt


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "scrypt$",
        "scrypt$abc$8$1$AA$AA",
        "scrypt$1024$8$1$AAAA$AAAA",
        "scrypt$1048576$8$1$AAAA$AAAA",
        "md5$x",
        "$argon2id$v=19$bad",
    ],
)
def test_bad_or_weak_stored_hashes_never_verify(stored):
    assert verify_password(PW, stored) is False


def test_password_length_limits():
    with pytest.raises(AuthError) as e:
        hash_password("short")
    assert e.value.key == "user_pw_short"
    with pytest.raises(AuthError):
        hash_password("x" * 2000)
    assert verify_password("x" * 2000, hash_password(PW)) is False


def test_argon2id_is_used_when_installed(monkeypatch):
    class FakeHasher:
        def hash(self, pw):
            return "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$" + pw[::-1]

        def verify(self, stored, pw):
            if stored.endswith("$" + pw[::-1]):
                return True
            raise ValueError("mismatch")

    fake = type(sys)("argon2")
    fake.PasswordHasher = FakeHasher
    monkeypatch.setitem(sys.modules, "argon2", fake)
    h = hash_password(PW)
    assert h.startswith("$argon2id$") and verify_password(PW, h) and not verify_password("wrong password!", h)
    monkeypatch.setitem(sys.modules, "argon2", None)  # extra removed: argon2 hashes stop working, scrypt ones don't
    assert verify_password(PW, h) is False
    assert verify_password(PW, hash_password(PW))


# accounts -----------------------------------------------------------------------------------------------------


def test_users_file_keeps_only_hashes_and_is_private():
    us = UserStore()
    us.add("Admin", PW, "admin")
    us.save()
    text = auth.users_path().read_text(encoding="utf-8")
    assert PW not in text and '"admin"' in text
    if os.name == "posix":
        assert auth.users_path().stat().st_mode & 0o077 == 0
    assert UserStore().check("admin", PW) == "admin"


@pytest.mark.parametrize("name", ["", "x" * 33, "bad name", "../etc", "ádmin", "-dash"])
def test_bad_user_names_are_refused(name):
    with pytest.raises(AuthError):
        UserStore().add(name, PW, "viewer")


def test_last_admin_cannot_be_removed_or_demoted():
    us = UserStore()
    us.add("boss", PW, "admin")
    us.add("staff", PW, "viewer")
    for fn in (lambda: us.remove("boss"), lambda: us.set_role("boss", "viewer")):
        with pytest.raises(AuthError) as e:
            fn()
        assert e.value.key == "user_last_admin"
    us.remove("staff")
    with pytest.raises(AuthError):
        us.add("boss", PW, "viewer")
    with pytest.raises(AuthError):
        us.add("other", PW, "root")


def test_unknown_user_and_wrong_password_look_the_same():
    us = UserStore()
    us.add("boss", PW, "admin")
    assert us.check("nobody", PW) is None and us.check("boss", "wrong password") is None and us.check("", "") is None


def test_damaged_users_file_stops_sign_in():
    auth.users_path().parent.mkdir(parents=True, exist_ok=True)
    auth.users_path().write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        UserStore()
    auth.users_path().write_text('{"users": []}', encoding="utf-8")
    with pytest.raises(ValueError):
        UserStore()


# sessions -----------------------------------------------------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


def test_sessions_expire_idle_and_absolute():
    clock = Clock()
    ss = Sessions(clock)
    sid = ss.create("boss", "admin")
    assert ss.get(sid).user == "boss" and len(sid) >= 40
    clock.now += auth.IDLE_SECONDS + 1
    assert ss.get(sid) is None
    sid = ss.create("boss", "admin")
    for _ in range(int(auth.SESSION_SECONDS // 3600) + 1):
        clock.now += 3600
        ss.get(sid)
    assert ss.get(sid) is None
    assert ss.get("") is None and ss.get("made-up") is None


def test_login_lockout_after_five_failures():
    clock = Clock()
    ss = Sessions(clock)
    for _ in range(auth.MAX_FAILURES):
        assert ss.locked("127.0.0.1|boss") == 0
        ss.failed("127.0.0.1|boss")
    assert ss.locked("127.0.0.1|boss") > 0
    assert ss.locked("127.0.0.1|staff") == 0  # another account isn't locked
    clock.now += auth.LOCK_SECONDS + 1
    assert ss.locked("127.0.0.1|boss") == 0


def test_tables_stay_bounded(monkeypatch):
    monkeypatch.setattr(auth, "MAX_TRACKED", 50)
    clock = Clock()
    ss = Sessions(clock)
    for i in range(200):
        ss.failed(f"127.0.0.1|user{i}")
        ss.create(f"user{i}", "viewer")
        clock.now += 1
    assert len(ss.failures) <= 50 and len(ss.items) <= 50
    assert ss.locked("127.0.0.1|user199") == 0


def test_password_checks_run_two_at_a_time(monkeypatch):
    us = UserStore()
    us.add("boss", PW, "admin")
    busy, peak, lock = [0], [0], threading.Lock()

    def slow_verify(pw, stored):
        with lock:
            busy[0] += 1
            peak[0] = max(peak[0], busy[0])
        time.sleep(0.05)
        with lock:
            busy[0] -= 1
        return False

    monkeypatch.setattr(auth, "verify_password", slow_verify)
    threads = [threading.Thread(target=us.check, args=("boss", "x")) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert peak[0] <= 2


# dashboard ----------------------------------------------------------------------------------------------------


@pytest.fixture
def biz():
    from whosonmywifi.web import Dashboard, serve

    us = UserStore()
    us.add("boss", PW, "admin")
    us.add("staff", PW, "viewer")
    us.save()
    dash = Dashboard(lambda: demo_result("en", seed=1), Store(), None, interval=0, users=UserStore())
    httpd, _ = serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    for _ in range(100):
        if dash.result:
            break
        time.sleep(0.05)
    yield dash, httpd.server_address[1]
    httpd.shutdown()


def call(port, method, path, body=None, token=None, cookie=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": "127.0.0.1"}
    data = json.dumps(body).encode() if body is not None else b""
    if method == "POST":
        h["Content-Type"] = "application/json"
        h["Content-Length"] = str(len(data))
    if token:
        h["X-Token"] = token
    if cookie:
        h["Cookie"] = cookie
    c.request(method, path, body=data or None, headers=h)
    r = c.getresponse()
    raw = r.read()
    out = r.status, r.getheader("Set-Cookie") or "", (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)
    c.close()
    return out


def login(dash, port, user="boss", password=PW):
    code, setc, body = call(port, "POST", "/api/login", {"user": user, "password": password}, dash.token)
    return code, setc.split(";")[0], body, setc


def test_business_mode_needs_a_session(biz):
    dash, port = biz
    code, _, body = call(port, "GET", "/api/session")
    assert code == 200 and body["business"] is True and body["user"] == "" and "tagline" in body["strings"]["id"]
    assert call(port, "GET", "/api/state")[0] == 401
    assert call(port, "GET", "/api/report.svg")[0] == 401
    assert call(port, "POST", "/api/scan", {}, dash.token)[0] == 401
    assert call(port, "GET", "/")[0] == 200  # the page itself (with the sign-in form) always loads


def test_login_sets_a_strict_cookie_and_opens_the_dashboard(biz):
    dash, port = biz
    code, cookie, body, raw = login(dash, port)
    assert code == 200 and body == {"ok": True, "user": "boss", "role": "admin"}
    assert "HttpOnly" in raw and "SameSite=Strict" in raw and "Path=/" in raw
    code, _, state = call(port, "GET", "/api/state", cookie=cookie)
    assert code == 200 and state["business"] is True and state["result"]["devices"]
    assert call(port, "GET", "/api/session", cookie=cookie)[2]["role"] == "admin"
    # logout ends it
    assert call(port, "POST", "/api/logout", {}, dash.token, cookie)[0] == 200
    assert call(port, "GET", "/api/state", cookie=cookie)[0] == 401


def test_login_needs_the_page_token(biz):
    _, port = biz
    assert call(port, "POST", "/api/login", {"user": "boss", "password": PW})[0] == 403


def test_wrong_password_then_lockout(biz):
    dash, port = biz
    for _ in range(auth.MAX_FAILURES):
        assert login(dash, port, password="wrong password")[0] == 401
    code, _, body, _ = login(dash, port)  # even the right password waits now
    assert code == 429 and body["error"] == "locked" and body["retry"] > 0
    assert login(dash, port, user="staff")[0] == 200


def test_viewer_can_look_but_not_name_devices(biz):
    dash, port = biz
    _, cookie, _, _ = login(dash, port, user="staff")
    assert call(port, "GET", "/api/state", cookie=cookie)[0] == 200
    assert call(port, "POST", "/api/scan", {}, dash.token, cookie)[0] == 200
    code, _, _ = call(port, "POST", "/api/known", {"mac": "c8:08:e9:10:20:30", "name": "TV"}, dash.token, cookie)
    assert code == 403 and dash.store.label_for("c8:08:e9:10:20:30") == ""
    _, admin, _, _ = login(dash, port)
    assert call(port, "POST", "/api/known", {"mac": "c8:08:e9:10:20:30", "name": "TV"}, dash.token, admin)[0] == 200
    assert dash.store.label_for("c8:08:e9:10:20:30") == "TV"


def test_removed_user_and_changed_password_end_sessions(biz):
    dash, port = biz
    _, staff, _, _ = login(dash, port, user="staff")
    _, boss, _, _ = login(dash, port)
    time.sleep(0.05)
    us = UserStore()
    us.remove("staff")
    us.set_password("boss", "a brand new password")
    us.save()
    future = time.time() + 5
    os.utime(auth.users_path(), (future, future))  # some file systems keep whole-second times
    assert call(port, "GET", "/api/state", cookie=staff)[0] == 401
    assert call(port, "GET", "/api/state", cookie=boss)[0] == 401
    assert login(dash, port)[0] == 401
    assert login(dash, port, password="a brand new password")[0] == 200


def test_session_cookie_from_before_login_is_not_kept(biz):
    dash, port = biz
    _, first, _, _ = login(dash, port)
    code, setc, _ = call(port, "POST", "/api/login", {"user": "boss", "password": PW}, dash.token, first)
    second = setc.split(";")[0]
    assert code == 200 and second != first
    assert call(port, "GET", "/api/state", cookie=first)[0] == 401
    assert call(port, "GET", "/api/state", cookie=second)[0] == 200


def test_audit_log_records_who_did_what_without_passwords(biz):
    dash, port = biz
    login(dash, port, password="wrong password")
    _, cookie, _, _ = login(dash, port)
    call(port, "POST", "/api/known", {"mac": "c8:08:e9:10:20:30", "name": "TV"}, dash.token, cookie)
    text = auth.audit_path().read_text(encoding="utf-8")
    events = [json.loads(line)["event"] for line in text.splitlines()]
    assert events == ["login_failed", "login", "label_set"]
    assert PW not in text and "wrong password" not in text
    if os.name == "posix":
        assert auth.audit_path().stat().st_mode & 0o077 == 0


def test_home_mode_has_no_login():
    from whosonmywifi.web import Dashboard, serve

    dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0)
    httpd, _ = serve(dash, port=0, open_browser=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        port = httpd.server_address[1]
        assert call(port, "GET", "/api/session")[2]["business"] is False
        assert call(port, "GET", "/api/state")[0] == 200
        assert call(port, "POST", "/api/login", {"user": "a", "password": PW}, dash.token)[0] == 400
        assert not auth.audit_path().exists()
    finally:
        httpd.shutdown()


# command line -------------------------------------------------------------------------------------------------


def run_cli(monkeypatch, argv, stdin=""):
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    return cli.main(argv)


def test_users_command(monkeypatch, capsys):
    assert run_cli(monkeypatch, ["users", "add", "Boss", "--role", "admin", "--password-stdin", "--lang", "en"], PW + "\n") == 0
    assert "Added boss (admin)" in capsys.readouterr().out
    assert run_cli(monkeypatch, ["users", "add", "staff", "--password-stdin", "--lang", "id"], PW + "\n") == 0
    assert "ditambahkan (viewer)" in capsys.readouterr().out
    assert run_cli(monkeypatch, ["users", "list"]) == 0
    out = capsys.readouterr().out
    assert "boss" in out and "staff" in out and PW not in out
    assert run_cli(monkeypatch, ["users", "add", "x", "--password-stdin", "--lang", "en"], "short\n") == 1
    assert "at least" in capsys.readouterr().err
    assert run_cli(monkeypatch, ["users", "remove", "boss", "--lang", "en"]) == 1
    assert "last admin" in capsys.readouterr().err
    assert run_cli(monkeypatch, ["users", "role", "staff", "--role", "admin", "--lang", "en"]) == 0
    assert run_cli(monkeypatch, ["users", "passwd", "staff", "--password-stdin", "--lang", "en"], "another long password\n") == 0
    assert UserStore().check("staff", "another long password") == "admin"
    assert run_cli(monkeypatch, ["users", "passwd", "ghost", "--password-stdin", "--lang", "en"], PW + "\n") == 1
    capsys.readouterr()
    assert run_cli(monkeypatch, ["users", "audit"]) == 0
    out = capsys.readouterr().out
    assert "user_added" in out and "user_role_changed" in out and PW not in out


def test_web_business_needs_an_admin(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["web", "--demo", "--business", "--no-open", "--lang", "en"])
    assert "admin account" in str(e.value)
