# Security Policy

## Reporting a vulnerability

Please **don't** open a public issue for security problems. Use GitHub's private reporting instead:
[Report a vulnerability](https://github.com/mansgaming712-hue/-Who-on-my-wifi/security/advisories/new).

> 🇮🇩 Nemu celah keamanan? Jangan bikin issue publik, laporkan lewat link di atas ya.

Things we especially care about:

- The web dashboard being reachable from another machine, or accepting changes without its token
- Anything that makes the tool scan outside the network the computer is on
- Anything that changes a router's configuration
- MAC addresses, full IPs or other private data leaking into the AI prompt or the Report Card
- Credentials (router password, API keys) being written to disk or logs

## Supported versions

Only the latest release on the `main` branch gets fixes.
