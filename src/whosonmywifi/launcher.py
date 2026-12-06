"""Entry point for the Windows .exe: a double-click (no arguments) opens the dashboard instead of a scan table."""

from __future__ import annotations

import sys

from . import cli
from .i18n import T, detect_lang


def launcher_argv(argv: list[str]) -> list[str]:
    """No arguments means a double-click, so open the dashboard; anything else works like the `wifiwho` command."""
    return list(argv) if argv else ["web"]


def main(argv: list[str] | None = None, pause=input) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    args = launcher_argv(raw)
    if raw:
        return cli.main(args)
    t = T(detect_lang())
    print(t("launcher_hint"))
    try:
        code = cli.main(args)
    except KeyboardInterrupt:
        code = 0
    if code:
        # A double-clicked window closes as soon as the program ends; keep it open so the error can be read.
        try:
            pause(t("launcher_pause"))
        except (EOFError, KeyboardInterrupt):
            pass
    return code


if __name__ == "__main__":
    raise SystemExit(main())
