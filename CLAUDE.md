# CLAUDE.md

Everything an agent needs is in [AGENTS.md](AGENTS.md); read it first.

@AGENTS.md

## The short version

- Own network only, read-only routers, no fake numbers, nothing that attacks or disrupts a device.
- Every user-facing string in English **and** Bahasa Indonesia (`i18n.py`, `static/index.html` `WEB`, `report.TEXT`).
- Standard library only at runtime. Never send MACs or full IPs to an AI provider.
- Run `pytest` and `ruff check .` before you say you're done. Use `wifiwho web --demo` for UI work.
