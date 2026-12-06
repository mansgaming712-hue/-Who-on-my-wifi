"""Alert channels for the monitor: Telegram, email (SMTP), a JSON webhook and syslog (``siem.py``). Standard library only.

Secrets come only from environment variables (see ``config.SECRET_ENV``) and are never logged: errors are
reported by channel name, without URLs that could contain a bot token.

Alerts carry device details (name, IP, MAC) to the channel you configured. That's the point of an alert, but it
means those details reach that service (e.g. Telegram's servers). Nothing is sent to any AI provider.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import smtplib
import ssl
import urllib.parse
import urllib.request
from email.message import EmailMessage

from . import __version__
from .config import SECRET_ENV, MonitorConfig

TELEGRAM_API = "https://api.telegram.org"
TIMEOUT = 15


class AlertError(RuntimeError):
    pass


class Channel:
    name = "base"

    def send(self, subject: str, text: str, payload: dict) -> None:  # pragma: no cover - interface
        raise NotImplementedError


def _post(url: str, body: bytes, headers: dict[str, str]) -> int:
    if not url.startswith(("https://", "http://")):
        raise AlertError("only http(s) URLs are allowed")
    req = urllib.request.Request(  # noqa: S310 - scheme checked above
        url, data=body, method="POST", headers={"User-Agent": f"whos-on-my-wifi/{__version__}", **headers}
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 - URL comes from the operator's config
            r.read(4096)
            return r.status
    except urllib.error.HTTPError as exc:
        raise AlertError(f"HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise AlertError(str(reason)) from None


class Telegram(Channel):
    name = "telegram"

    def __init__(self, token: str, chat_id: str, api: str | None = None):
        self.token, self.chat_id = token, chat_id
        self.api = (api or os.environ.get("WHOSONMYWIFI_TELEGRAM_API") or TELEGRAM_API).rstrip("/")

    def send(self, subject: str, text: str, payload: dict) -> None:
        body = urllib.parse.urlencode({"chat_id": self.chat_id, "text": f"{subject}\n\n{text}"[:4000]}).encode()
        # The token is part of the URL; _post never includes the URL in its errors.
        _post(f"{self.api}/bot{self.token}/sendMessage", body, {"Content-Type": "application/x-www-form-urlencoded"})


class Email(Channel):
    name = "email"

    def __init__(
        self, host: str, port: int, sender: str, to: list[str], user: str = "", password: str = "", starttls: bool = True
    ):
        self.host, self.port, self.sender, self.to = host, port, sender, to
        self.user, self.password, self.starttls = user, password, starttls

    def _message(self, subject: str, text: str, to: list[str] | None = None) -> EmailMessage:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.sender or self.user or f"whos-on-my-wifi@{self.host}"
        msg["To"] = ", ".join(to or self.to)
        msg.set_content(text)
        return msg

    def send(self, subject: str, text: str, payload: dict) -> None:
        self._deliver(self._message(subject, text))

    def send_file(self, subject: str, text: str, filename: str, data: bytes, to: list[str] | None = None) -> None:
        """Mail with one PDF attached (the scheduled audit report), to ``to`` or the alert recipients."""
        msg = self._message(subject, text, to)
        msg.add_attachment(data, maintype="application", subtype="pdf", filename=filename)
        self._deliver(msg)

    def _deliver(self, msg: EmailMessage) -> None:
        try:
            ctx = ssl.create_default_context()
            if self.port == 465:
                smtp: smtplib.SMTP = smtplib.SMTP_SSL(self.host, self.port, timeout=TIMEOUT, context=ctx)
            else:
                smtp = smtplib.SMTP(self.host, self.port, timeout=TIMEOUT)
            with smtp:
                if self.starttls and self.port != 465:
                    smtp.starttls(context=ctx)
                if self.user:
                    smtp.login(self.user, self.password)
                smtp.send_message(msg)
        except (smtplib.SMTPException, OSError, ssl.SSLError) as exc:
            raise AlertError(f"{type(exc).__name__}: {exc}"[:200]) from None


class Webhook(Channel):
    name = "webhook"

    def __init__(self, url: str, secret: str = ""):
        self.url, self.secret = url, secret

    def send(self, subject: str, text: str, payload: dict) -> None:
        # "text" makes it readable as-is in Slack, Mattermost and Teams-style incoming webhooks.
        body = json.dumps({"text": f"{subject}\n{text}", **payload}, ensure_ascii=False).encode()
        headers = {"Content-Type": "application/json"}
        if self.secret:
            headers["X-WhosOnMyWiFi-Signature"] = "sha256=" + hmac.new(self.secret.encode(), body, hashlib.sha256).hexdigest()
        _post(self.url, body, headers)


def channels_from_config(cfg: MonitorConfig, env: dict[str, str] | None = None) -> tuple[list[Channel], list[str]]:
    """Build the configured channels. Returns (channels, problems) where problems name missing secrets."""
    env = dict(os.environ) if env is None else env
    out: list[Channel] = []
    problems: list[str] = []
    if cfg.telegram_chat:
        token = env.get(SECRET_ENV["telegram"], "")
        if token:
            out.append(Telegram(token, cfg.telegram_chat))
        else:
            problems.append(f"telegram: set {SECRET_ENV['telegram']}")
    if cfg.email.host:
        password = env.get(SECRET_ENV["smtp"], "")
        if cfg.email.user and not password:
            problems.append(f"email: set {SECRET_ENV['smtp']}")
        else:
            e = cfg.email
            out.append(Email(e.host, e.port, e.sender, e.to, e.user, password, e.starttls))
    if cfg.webhook_url:
        out.append(Webhook(cfg.webhook_url, env.get(SECRET_ENV["webhook"], "")))
    if cfg.syslog.host:
        from .siem import Syslog

        sy = cfg.syslog
        try:
            out.append(Syslog(sy.host, sy.port, sy.protocol, sy.format, sy.ca))
        except (OSError, ValueError):
            problems.append(f"syslog: can't read the CA file {sy.ca}")
    return out, problems


def deliver(channels: list[Channel], subject: str, text: str, payload: dict) -> tuple[list[str], dict[str, str]]:
    """Send to every channel. One failing channel never stops the others. Returns (ok_names, {name: error})."""
    ok: list[str] = []
    failed: dict[str, str] = {}
    for ch in channels:
        try:
            ch.send(subject, text, payload)
            ok.append(ch.name)
        except AlertError as exc:
            failed[ch.name] = str(exc)
        except Exception as exc:  # never let an alert bug kill the monitor
            failed[ch.name] = f"{type(exc).__name__}: {exc}"[:200]
    return ok, failed
