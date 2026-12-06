# Security

[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

## English

### Reporting a vulnerability

Please don't open a public issue for security problems. Report them privately through GitHub:
[Report a vulnerability](https://github.com/mansgaming712-hue/whos-on-my-wifi/security/advisories/new)
(the repository's **Security** tab, then **Report a vulnerability**). You'll get a reply there.

Things we especially care about:

- The dashboard being reachable from another machine, or accepting changes without its token
- Anything that makes the tool scan outside the network the computer is on
- Anything that changes a router's configuration
- MAC addresses, full IPs or other private data leaking into the AI prompt or the Report Card
- Credentials (router password, API keys, bot tokens) being written to disk or logs
- Text sent by a device on the network (its name, UPnP fields) that can run code or change what the terminal or
  dashboard shows

Only the latest version on `main` gets fixes.

### Security checklist

This is what was checked, how, and the result. It describes the code as it is; it isn't a guarantee that there are
no bugs. Last full review: 2026-11-28.

**Scope and behaviour**

- **Only your own network:** the scan target always comes from the computer's own address and subnet, only private
  ranges (10.x, 172.16-31.x, 192.168.x, 100.64.x), shrunk to a /24 when bigger. There is no option to scan another
  range or a public address. The always-on monitor also needs `authorized = yes` and the exact network in its
  config. *Tests:* `test_netinfo.py`, `test_robustness.py`, `test_monitor.py`.
- **Look, don't touch:** no ARP spoofing, deauth, blocking, password guessing, traffic capture or interception.
  What it sends: ping, one empty UDP packet per address, mDNS/NetBIOS name queries, one UPnP search, a TCP connect
  to a few common ports. *Checked by code review.*
- **Routers are read-only:** the MikroTik plugin only sends `print` commands, a short `/tool/torch` traffic sample
  and the login. *Test:* `test_mikrotik_plugin_only_reads`.
- **No made-up numbers:** traffic is shown only when a router measured it, otherwise "unavailable".
  *Tests:* `test_accuracy.py`, `test_monitor.py`.

**Dashboard**

- Listens on `127.0.0.1` by default. `--lan` opens it to this computer's own private address, and only together
  with business mode and HTTPS (your own certificate and key, TLS 1.2 or newer). Without all of them, or on a
  public address, it refuses to start. There is no option to listen on every interface. *Tests:* `test_lan.py`.
- With `--lan`: the session cookie is also `Secure`; the `Host` header must be the LAN address; at most 64
  connections are handled at once, and a connection that stalls (also during the TLS handshake) is closed after
  30 seconds, so one slow client can't block others. The certificate and key are only read, never copied, logged
  or shown in errors.
- Path trace (`Trace the path`, `wifiwho path`): runs the system's `traceroute`/`tracepath`/`tracert` with a fixed
  argument list and a fixed target, at most 4 hops, one at a time, at most every 20 seconds, with a 30-second
  timeout. Only hop numbers, IPv4 addresses and times are read from its output. *Tests:* `test_netpath.py`.
- Live ping (`Start live ping`, `/api/ping`): only the fixed list of hostnames in `pingwatch.TARGETS`, no way to add
  a host or an address. One round per call, at most one a second whatever the number of tabs, each try a TCP connect
  to port 443 with a 2-second timeout, closed at once with no data sent. A try stuck in a slow name lookup is counted
  as lost and not stacked up. Needs the token (and a viewer session in business mode); resolved addresses are never
  sent to the browser. The dashboard stops asking when you press Stop or leave the tab. *Tests:* `test_pingwatch.py`.
- Rooms: only admins can set them (checked on the server), the MAC is validated, room names are cleaned and cut to
  40 characters, also when the state file is edited by hand. *Tests:* `test_rooms_history.py`.
- Checks the `Host` header (blocks DNS-rebinding attacks from websites you visit).
- Every change (POST) needs a random token made at start-up, compared in constant time.
- Headers: a strict Content-Security-Policy, `frame-ancestors 'none'` and `X-Frame-Options: DENY` (no clickjacking),
  `nosniff`, `no-referrer`, no CORS.
- Request bodies are limited to 10 kB, must be a JSON object, and MAC addresses and names are validated.
- All device text is HTML-escaped before it's shown.
- *Tests:* `test_security.py` (headers, bad tokens, bad Host, negative or huge lengths, wrong JSON types, label
  cleaning).

**Untrusted input from the network**

- Device names, UPnP fields, router lease names and vendor classes, and error messages have control characters,
  terminal escape codes and bidi overrides removed, and are length-limited, before they're stored or printed.
- `wifiwho update-oui` downloads only from the fixed IEEE `https` address, refuses a list over 64 MB or with fewer
  than 1,000 entries, cleans every maker name, and keeps using the built-in list if anything fails.
  *Test:* `test_detection.py`.
- The Report Card SVG escapes all text.
- UPnP descriptions are only fetched over `http` from the same IP that answered, and size-limited.
- *Tests:* `test_security.py`, `test_accuracy.py`.

**Commands and injection**

- Every subprocess call uses a fixed argument list, never `shell=True`, and has a timeout. *Test:*
  `test_no_shell_true_anywhere`.
- Desktop notifications pass device names as data, never inside a script. *Found and fixed in this review:* on
  Windows a device name containing `$(...)` could have run a PowerShell command when `--notify` was on. On macOS a
  name with special characters could break the AppleScript. *Test:* `test_notification_never_puts_device_text_into_a_script`.
- All outgoing HTTP requests only allow `http`/`https` URLs.

**Multi-site: central server and agents** (`wifiwho central`, `[central]` in monitor.ini)

- One random 256-bit token per site, shown once; only its SHA-256 is kept in `agents.json` (readable by your user
  only), compared in constant time against every site. A damaged `agents.json` lets no agent in. `rotate` and
  `remove` take effect on the next report, without a restart.
- The site name comes from the token, never from the report, so one site can't write as another.
- The server listens on `127.0.0.1` (plain HTTP, for a TLS reverse proxy or an SSH tunnel), or with `--lan` on this
  computer's private address over HTTPS only (same rules as the dashboard: TLS 1.2+, 64 connections, 30-second
  timeout). It only accepts `POST /api/agent/report`.
- Every report is checked before it's stored: a private network and private addresses only, valid MACs, known
  device types, finite non-negative numbers, a time within the last 7 days, at most 4,096 devices, 500 events and
  2 MB. Text is cleaned like any network text. Refusals are written to the audit log with the reason.
- Wrong tokens are counted per client address: over 20 in 10 minutes gives 429 and an audit entry. A correct token
  is always let in, so one noisy client behind the same proxy can't lock out real agents.
- Agents only send to `https://` (certificate and host name always checked; `ca =` for your own CA) or to
  `http://127.0.0.1`/`localhost` through a tunnel. The token comes only from `WHOSONMYWIFI_AGENT_TOKEN`; the config
  refuses a token in the file. Up to 50 unsent reports are kept in memory, never on disk.
- *Tests:* `test_central.py` (45 tests: tokens, damaged files, every refusal, rate limit, queueing, CLI).

**Router and modem/ONT identification** (after a path trace)

- Contacts only your router and the private box right after it, never hops further out (they usually belong to the
  ISP), and only private addresses.
- One `GET /` on port 80, at most two redirects that stay on the same address and port over http, the first 64 KB,
  6 seconds in total (a watchdog cuts off a box that drips bytes slowly). No user name, password, cookie or form is
  ever sent; no other ports or pages are tried; no default passwords.
- The patterns that read the page are bounded, so a hostile page can't make them slow. Everything read is cleaned
  before it's shown, and every result names its sources and confidence, or says "not detected".
- *Tests:* `test_ontdetect.py` (sample pages, redirects off the box, loops, size cap, slow box, hostile pages, only
  private addresses).

**Switches over SNMP** (`wifiwho snmp`)

- Read only: the encoder only builds Get, GetNext and GetBulk and refuses anything else; there is no Set.
  Only private IPv4 switches; the community comes only from `WHOSONMYWIFI_SNMP_COMMUNITY` and is never stored.
- Replies are parsed as untrusted: every length is bounds-checked, OIDs and integers have size limits, the request
  id is random and must match, only the switch's own address and port is listened to, and a walk stops at 5,000
  rows, 30 seconds, or an OID that doesn't move forward. Text from the switch goes through `safe_text`.
  *Tests:* `test_snmp.py` (3,000 mutated packets, a looping fake switch, stray packets past the deadline).
- Topology view (`[snmp] switches` in monitor.ini): the same read-only reads, only when someone opens the view or
  presses Read again (at most every 30 s; a viewer login and the page token in business mode, written to the audit
  log). LLDP neighbours are followed only when their management address is inside `[site] network`, this computer's
  network or a configured switch's /24, and only private IPv4; at most `max_switches` (1–64) switches and 90 seconds
  per read. A switch that doesn't answer is drawn "Not answering", one that wasn't read "Not read"; nothing is guessed.
  *Tests:* `test_topology.py`.

**Sensors** (`[sensor:Name]` in monitor.ini)

- Each sensor checks exactly one target you wrote down: one host (ping), one host and port (TCP connect, closed at
  once, no data sent), one http(s) URL (one GET, headers only, the body isn't read; redirects only to http(s), at most
  5) or one DNS question. Hosts are checked to be a single name or address: no ranges, CIDR, broadcast, multicast
  or anything that starts with `-` (so nothing reaches `ping` as an option). At most 50 sensors, run once per
  monitor cycle, so a sensor can't be turned into a scan. URLs can't carry a user or password.
- DNS replies are read as untrusted: only the server you named, the random query id must match, and anything else
  is ignored until the timeout. A check that fails or crashes is "failed", never a guess; a time that wasn't
  measured is stored as NULL and shown as "unavailable". Alerts go only to your channels, only on a status change.
  *Tests:* `test_sensors.py`.

**Prometheus `/metrics` and the scheduled report** (`docs/METRICS.md`)

- `/metrics` is read-only and has the same `Host` check as the rest of the dashboard. In business mode it needs a
  session or `Authorization: Bearer` with `WHOSONMYWIFI_METRICS_TOKEN` (compared in constant time; tokens under 24
  characters are ignored, so a weak one can't open it). It exports counts, times and sensor names, never MACs or
  device names. Unmeasured numbers are left out, not exported as 0.
- The audit report goes only to your `[email]` server and recipients, at most once per scheduled time (remembered in
  the history file), and a failed send waits an hour before trying again.
  *Tests:* `test_metrics_report.py`.

**Syslog / SIEM and exports** (`[syslog]`, `wifiwho export`)

- Plain udp/tcp syslog only to a private address, resolved once and used as resolved (no DNS rebinding); anything
  else needs TLS 1.2+ with the certificate and its name checked.
- Every field is cleaned, then escaped for its format (CEF header and extensions, RFC 5424 structured data, JSON),
  so a device name can't add a field or a second log line. Demo events are marked as demo. *Tests:*
  `test_siem_audit.py`.

**Audit reports** (`wifiwho audit`, `export --format csv`)

- Counts come only from the history file. Reports contain names, IPs and MACs and are written with mode 0600 (also
  when the file was already there). CSV cells that could start a formula get a leading `'`. The PDF writer escapes
  text and writes no scripts, links, forms or embedded files. *Tests:* `test_siem_audit.py`.

**Container** (`Dockerfile`, `compose.yaml`)

- Runs as uid 10001, not root; Compose adds a read-only root filesystem, `cap_drop: ALL`, `no-new-privileges` and a
  tmpfs `/tmp`. The data volume is mode 0700 and `./config` is mounted read-only. `.env`, keys, databases and
  reports are kept out of the image by `.dockerignore`. CI builds the image and runs it this way.

**Business-mode login** (`wifiwho web --business`; home mode has no login)

- Passwords: 10 to 1,024 characters, stored only as scrypt hashes (N=2^15, r=8, p=1, random 16-byte salt), or
  argon2id when `argon2-cffi` is installed. Hashes are compared in constant time. Hashes with weaker or out-of-range
  settings are refused. Bcrypt isn't used, since it would need a package on every install.
- `users.json` and `audit.log` are created readable by your user only (Linux, macOS). A damaged `users.json` stops
  every sign-in instead of letting anyone in.
- A wrong user name and a wrong password give the same answer and take about the same time.
- Five failed tries for one account lock it for five minutes.
- Sessions: a new random 256-bit id at every sign-in (no session fixation), in an `HttpOnly`, `SameSite=Strict`
  cookie, ended after 2 hours idle, 12 hours total, sign-out, or a dashboard restart. Removing an account, changing
  its role or resetting its password applies to open sessions at once.
- CSRF: every POST, the sign-in included, also needs the page's random token in a header, which another website
  can't read.
- Viewers can't name devices; the server checks the role on every request, not just the page.
- The audit log records sign-ins, failures, lockouts, sign-outs, renames, rescans and account changes, with time,
  user and client address. Never a password.
- Business mode alone doesn't open the dashboard to the network; that needs `--lan` with HTTPS (above).
- At most two password checks run at once, and the session and failure tables have a size limit, so a flood of
  sign-in attempts can't use up memory.
- *Tests:* `test_auth.py` (35 tests).

**Secrets and privacy**

- Router, SMTP, Telegram and webhook secrets come only from environment variables. The config file refuses any key
  named like a password, token or secret. Secrets aren't written to disk or logs, and the Telegram token never
  appears in error messages. *Tests:* `test_monitor.py`.
- The AI helper (off by default) only sends vendor, hostname, open ports and the last part of the IP. Never MACs or
  full IPs. *Test:* `test_ai_prompt_never_contains_macs_or_full_ips`.
- The Report Card has no IPs, MACs, names or labels. *Test:* `test_report_svg_has_no_private_data`.
- Everything else (labels, history, settings) stays in local files on your computer.

**Files**

- The state file is written atomically. A damaged state file is kept as a copy instead of being overwritten.
  The sample config is never overwritten. *Tests:* `test_robustness.py`.

**Automated checks on every push (GitHub Actions)**

- Tests on Ubuntu, macOS and Windows with Python 3.9 to 3.13, and a test coverage report.
- Lint including the bandit security rules (`ruff`, rule set `S`), and type checking (`mypy`).
- CodeQL code scanning for Python, JavaScript and the workflows themselves (also weekly).
- Dependency audit: `pip-audit` for the optional AI extras and dev tools, `npm audit` for the promo video.
  The tool itself has no runtime dependencies.
- Secret scan of the full git history (`gitleaks`). Dependabot keeps actions and packages up to date.

**Results of the 2026-11-28 review**

- Fixed: the Windows/macOS notification injection above; terminal escape codes in device names; the dashboard
  accepting a negative or non-number length or a non-object JSON body (crash, no data exposure); token compared
  with `!=` instead of in constant time; missing clickjacking headers; a damaged state file being overwritten;
  tracebacks on unwritable folders and on consoles that can't show some characters; out-of-range command-line
  values; non-http URLs from environment variables.
- Fixed in the detection update: `update-oui` printed a traceback when the download was incomplete and its message
  was English only; maker names from the download weren't cleaned; the download had no size limit.
- Found while building the login, fixed before release: many sign-in attempts at once could each hold 32 MB for
  hashing; failure and session records could grow without limit.
- `npm audit` for `promo/`: 0 known vulnerabilities. Manual search of the whole git history for keys, tokens and
  personal email addresses: none found (only placeholder passwords in the MikroTik guide).

**Results of the stage 5 review (dashboard views, rooms, path, history, `--lan`)**

- Fixed: the state file's record of earlier scans wasn't read back after a restart, so every device looked new on
  the first scan after one (and "went offline" couldn't be detected). Found while adding rooms.
- Fixed before release: the path view counted documentation addresses as private; hand-edited room names weren't
  cleaned; with `--lan`, a client that opened a connection and sent nothing could have held the server during the
  TLS handshake (now done per connection with a timeout, plus a cap on connections).
- `.gitignore` now keeps out `.env` files, keys, certificates, local databases, accounts and logs, and
  [`.env.example`](.env.example) lists the settings. The full git history was searched again for keys, tokens,
  private keys and secret files: none found.

**Results of the stage 6 review (multi-site, Sites view, router/ONT identification)**

- Fixed before release: a deeply nested JSON report raised an error the server didn't catch (the request failed
  with a traceback instead of a clean 400; no data exposure); a box could have kept the path trace busy by sending
  its page one byte at a time (now a 6-second total limit); the page patterns could be made slow by a page with
  long runs of spaces or many unclosed `<title>` tags (now bounded); wrong-token rate limiting could also have
  blocked a correct agent behind the same address (now a correct token always gets in).
- Identification first contacted every private hop on the path; private hops past your modem usually belong to the
  ISP, so it now stops at the box right after your router.

**Results of the stage 7 review (SNMP, syslog/SIEM, exports, audit reports, container)**

- Fixed before release: a stream of packets from another address could have kept an SNMP read waiting past its
  30-second limit; a switch could send a huge integer (now refused); plain syslog checked a name's address and then
  looked it up again to send, so a name that changed in between could have reached a public address (now resolved
  once); an export written over an existing file kept that file's wider permissions (now always 0600).
- A spreadsheet formula in a device name, CEF/syslog field injection and PDF text breaking out of its string were
  tried in tests and are blocked.

**Results of the stage 8 review (screenshots, GIF, docs)**

- Every image in `docs/img/` was recorded from `--demo` and checked by eye: no real addresses, names, MACs or
  tokens. The PNGs carry no camera or location metadata. The dashboard now shows its demo label in the header on
  every view, not only on the overview.

**Known limits and open items**

- Multi-site: the central server has no per-agent IP allow-list and no mutual TLS yet; a leaked token lets someone
  send made-up scans for that site until you `rotate` it. Agents and server should talk over a VPN or a TLS proxy.
- Router/ONT identification hasn't been run against real ISP devices from here; see docs/TESTING.md.
- Business mode has no two-factor sign-in yet. With `--lan`, the lockout is per account and client address, so
  someone trying from many addresses gets more tries; use long passwords. HSTS isn't sent, so a self-signed
  certificate can be replaced later without browsers refusing the page.
- Login lockout is per account and kept in memory, so it resets when the dashboard restarts.
- The router API on port 8728 sends the login without encryption. Use `--router-ssl` (port 8729) where you can.
- The container no longer runs as root, so `ping` inside it needs the host's `net.ipv4.ping_group_range` to allow
  it; without that, devices are found from the ARP table only. The image has only been built here without its apt
  packages; CI builds the real one.
- SNMP is v2c only: the community crosses your LAN in clear text. SNMPv3 isn't supported yet. Not tested against a
  real switch, only a fake one.
- The syslog structured-data ID uses the RFC 5612 example enterprise number (32473), not a registered one. The
  formats haven't been tested against a real SIEM.
- Audit reports contain names, IPs and MACs; handle them as internal documents.
- Anyone who can log in to the same computer can open the dashboard on `127.0.0.1` while it runs.
- Tested on CI runners and with recorded sample data. Real routers, ONTs and home networks are tested by hand; see
  [docs/TESTING.md](docs/TESTING.md).

## Bahasa Indonesia

### Melaporkan celah keamanan

Jangan bikin issue publik untuk masalah keamanan. Laporkan secara privat lewat GitHub:
[Laporkan celah](https://github.com/mansgaming712-hue/whos-on-my-wifi/security/advisories/new)
(tab **Security** di repo, lalu **Report a vulnerability**). Balasannya ada di sana.

Yang paling penting buat kami:

- Dashboard bisa dibuka dari komputer lain, atau menerima perubahan tanpa token
- Apa pun yang bikin alat ini scan di luar jaringan tempat komputernya nyambung
- Apa pun yang mengubah pengaturan router
- MAC, IP lengkap atau data pribadi lain bocor ke prompt AI atau Rapor WiFi
- Kredensial (password router, API key, token bot) tersimpan di disk atau log
- Teks dari perangkat di jaringan (namanya, data UPnP) yang bisa menjalankan kode atau mengubah tampilan terminal
  atau dashboard

Cuma versi terbaru di `main` yang dapat perbaikan.

### Daftar cek keamanan

Ini yang dicek, caranya, dan hasilnya. Ini menggambarkan kodenya apa adanya, bukan jaminan bebas bug.
Review lengkap terakhir: 2026-11-28.

**Cakupan dan perilaku**

- **Cuma jaringan sendiri:** target scan selalu dari alamat dan subnet komputer itu sendiri, cuma rentang privat
  (10.x, 172.16-31.x, 192.168.x, 100.64.x), dikecilkan ke /24 kalau lebih besar. Nggak ada opsi untuk scan rentang
  lain atau IP publik. Monitor nonstop juga butuh `authorized = yes` dan jaringan yang persis sama di config-nya.
  *Tes:* `test_netinfo.py`, `test_robustness.py`, `test_monitor.py`.
- **Cuma lihat, nggak sentuh:** nggak ada ARP spoofing, deauth, blokir, tebak password, rekam atau sadap trafik.
  Yang dikirim: ping, satu paket UDP kosong per alamat, query nama mDNS/NetBIOS, satu pencarian UPnP, koneksi TCP ke
  beberapa port umum. *Dicek lewat review kode.*
- **Router cuma dibaca:** plugin MikroTik cuma kirim perintah `print`, sampel trafik singkat `/tool/torch`, dan
  login. *Tes:* `test_mikrotik_plugin_only_reads`.
- **Nggak ada angka karangan:** pemakaian cuma ditampilkan kalau router yang mengukur, selain itu "nggak tersedia".

**Dashboard**

- Secara bawaan cuma dengar di `127.0.0.1`. `--lan` membukanya di alamat privat komputer ini, dan cuma bersama
  mode bisnis dan HTTPS (sertifikat dan key milikmu sendiri, TLS 1.2 ke atas). Kalau ada yang kurang, atau di alamat
  publik, nggak mau jalan. Nggak ada opsi untuk dengar di semua interface. *Tes:* `test_lan.py`.
- Dengan `--lan`: cookie sesi juga `Secure`; header `Host` harus alamat LAN-nya; paling banyak 64 koneksi
  dilayani sekaligus, dan koneksi yang macet (termasuk waktu handshake TLS) ditutup setelah 30 detik, jadi satu
  klien lambat nggak bisa menahan yang lain. Sertifikat dan key cuma dibaca, nggak pernah disalin, dicatat atau
  muncul di pesan error.
- Lacak jalur (`Lacak jalurnya`, `wifiwho path`): menjalankan `traceroute`/`tracepath`/`tracert` sistem dengan
  argumen dan tujuan tetap, paling banyak 4 lompatan, satu per satu, paling sering tiap 20 detik, batas waktu 30
  detik. Dari output-nya cuma nomor lompatan, alamat IPv4 dan waktu yang dibaca. *Tes:* `test_netpath.py`.
- Ping live (`Mulai ping live`, `/api/ping`): cuma daftar nama host tetap di `pingwatch.TARGETS`, nggak ada cara
  menambah host atau alamat. Satu putaran per panggilan, paling sering sekali sedetik berapa pun tab yang terbuka,
  tiap percobaan koneksi TCP ke port 443 dengan batas 2 detik, langsung ditutup tanpa kirim data. Percobaan yang
  macet di pencarian nama dihitung hilang dan nggak ditumpuk. Butuh token (dan sesi viewer di mode bisnis); alamat
  hasil pencarian nama nggak pernah dikirim ke browser. Dashboard berhenti minta kalau kamu tekan Berhenti atau
  pindah tab. *Tes:* `test_pingwatch.py`.
- Kamar: cuma admin yang bisa mengatur (dicek di server), MAC divalidasi, nama kamar dibersihkan dan dipotong 40
  karakter, juga kalau file state diedit manual. *Tes:* `test_rooms_history.py`.
- Header `Host` dicek (mencegah serangan DNS rebinding dari website yang kamu buka).
- Tiap perubahan (POST) butuh token acak yang dibuat waktu start, dibandingkan dengan waktu konstan.
- Header: Content-Security-Policy ketat, `frame-ancestors 'none'` dan `X-Frame-Options: DENY` (anti clickjacking),
  `nosniff`, `no-referrer`, tanpa CORS.
- Body request maksimal 10 kB, harus objek JSON, MAC dan nama divalidasi.
- Semua teks dari perangkat di-escape sebelum ditampilkan.
- *Tes:* `test_security.py`.

**Input yang nggak dipercaya dari jaringan**

- Nama perangkat, data UPnP, nama dan vendor class dari lease router, dan pesan error dibersihkan dari karakter
  kontrol, kode escape terminal dan bidi override, dan dibatasi panjangnya, sebelum disimpan atau ditampilkan.
- `wifiwho update-oui` cuma download dari alamat `https` IEEE yang tetap, menolak daftar di atas 64 MB atau yang
  isinya kurang dari 1.000 entri, membersihkan tiap nama merek, dan tetap pakai daftar bawaan kalau ada yang gagal.
  *Tes:* `test_detection.py`.
- SVG Rapor WiFi meng-escape semua teks.
- Deskripsi UPnP cuma diambil lewat `http` dari IP yang sama yang menjawab, dan ukurannya dibatasi.

**Perintah dan injeksi**

- Semua pemanggilan subprocess pakai daftar argumen tetap, nggak pernah `shell=True`, dan ada batas waktunya.
- Notifikasi desktop mengirim nama perangkat sebagai data, nggak pernah di dalam script. *Ditemukan dan diperbaiki
  di review ini:* di Windows, nama perangkat yang berisi `$(...)` bisa menjalankan perintah PowerShell waktu
  `--notify` nyala. Di macOS, nama dengan karakter khusus bisa merusak AppleScript-nya.
- Semua request HTTP keluar cuma boleh ke URL `http`/`https`.

**Multi-lokasi: server pusat dan agen** (`wifiwho central`, `[central]` di monitor.ini)

- Satu token acak 256-bit per lokasi, ditampilkan sekali; yang disimpan cuma SHA-256-nya di `agents.json` (cuma
  bisa dibaca user kamu), dibandingkan dalam waktu konstan ke semua lokasi. `agents.json` yang rusak nggak
  membiarkan agen mana pun masuk. `rotate` dan `remove` berlaku di laporan berikutnya, tanpa restart.
- Nama lokasi diambil dari token, bukan dari laporan, jadi satu lokasi nggak bisa nulis sebagai lokasi lain.
- Server dengar di `127.0.0.1` (HTTP biasa, untuk reverse proxy TLS atau SSH tunnel), atau dengan `--lan` di alamat
  privat komputer ini lewat HTTPS saja (aturannya sama dengan dashboard: TLS 1.2+, 64 koneksi, batas waktu 30
  detik). Cuma menerima `POST /api/agent/report`.
- Tiap laporan dicek sebelum disimpan: cuma jaringan dan alamat privat, MAC valid, jenis perangkat yang dikenal,
  angka terbatas dan nggak negatif, waktu dalam 7 hari terakhir, maksimal 4.096 perangkat, 500 kejadian dan 2 MB.
  Teksnya dibersihkan seperti teks jaringan lainnya. Penolakan dicatat di audit log beserta alasannya.
- Token salah dihitung per alamat klien: lebih dari 20 dalam 10 menit dapat 429 dan dicatat di audit log. Token
  yang benar selalu boleh masuk, jadi satu klien berisik di belakang proxy yang sama nggak bisa mengunci agen asli.
- Agen cuma mengirim ke `https://` (sertifikat dan nama host selalu dicek; `ca =` untuk CA milikmu) atau ke
  `http://127.0.0.1`/`localhost` lewat tunnel. Token cuma dari `WHOSONMYWIFI_AGENT_TOKEN`; config menolak token di
  dalam file. Sampai 50 laporan yang belum terkirim disimpan di memori, nggak pernah di disk.
- *Tes:* `test_central.py` (45 tes: token, file rusak, semua jenis penolakan, batas percobaan, antrean, CLI).

**Mengenali router dan modem/ONT** (setelah melacak jalur)

- Cuma menghubungi router kamu dan perangkat privat tepat sesudahnya, nggak pernah hop yang lebih jauh (biasanya
  milik ISP), dan cuma alamat privat.
- Satu `GET /` di port 80, maksimal dua redirect yang tetap di alamat dan port yang sama lewat http, 64 KB pertama,
  total 6 detik (watchdog memutus perangkat yang mengirim byte pelan-pelan). Nggak pernah mengirim nama user,
  password, cookie atau form; nggak mencoba port atau halaman lain; nggak mencoba password bawaan.
- Pola pembaca halamannya dibatasi, jadi halaman jahat nggak bisa bikin lambat. Semua yang dibaca dibersihkan
  sebelum ditampilkan, dan tiap hasil menyebut sumber dan tingkat keyakinannya, atau "nggak terdeteksi".
- *Tes:* `test_ontdetect.py` (contoh halaman, redirect keluar perangkat, loop, batas ukuran, perangkat lambat,
  halaman jahat, cuma alamat privat).

**Switch lewat SNMP** (`wifiwho snmp`)

- Cuma baca: encoder-nya cuma bisa bikin Get, GetNext dan GetBulk dan menolak yang lain; nggak ada Set. Cuma
  switch dengan IPv4 privat; community cuma dari `WHOSONMYWIFI_SNMP_COMMUNITY` dan nggak pernah disimpan.
- Balasan dibaca sebagai input nggak dipercaya: setiap panjang dicek batasnya, OID dan angka punya batas ukuran,
  request id acak dan harus cocok, cuma alamat dan port switch itu yang didengar, dan pembacaan berhenti di 5.000
  baris, 30 detik, atau OID yang nggak maju. Teks dari switch lewat `safe_text`. *Tes:* `test_snmp.py` (3.000 paket
  yang diacak, switch palsu yang berputar, paket nyasar sampai batas waktu).
- Tampilan Topologi (`[snmp] switches` di monitor.ini): pembacaan read-only yang sama, cuma waktu ada yang buka
  tampilan itu atau tekan Baca lagi (paling sering tiap 30 detik; di mode bisnis butuh login viewer dan token halaman,
  dan dicatat di log audit). Tetangga LLDP cuma diikuti kalau alamat manajemennya ada di `[site] network`, jaringan
  komputer ini, atau /24 dari switch yang diatur, dan cuma IPv4 privat; paling banyak `max_switches` (1–64) switch dan
  90 detik per pembacaan. Switch yang nggak jawab digambar "Nggak menjawab", yang nggak terbaca "Nggak dibaca"; nggak ada
  yang dikira-kira. *Tes:* `test_topology.py`.

**Sensor** (`[sensor:Nama]` di monitor.ini)

- Tiap sensor cuma ngecek satu target yang kamu tulis: satu host (ping), satu host dan port (koneksi TCP, langsung
  ditutup, nggak kirim data), satu URL http(s) (satu GET, cuma header, isinya nggak dibaca; redirect cuma ke http(s),
  paling banyak 5) atau satu pertanyaan DNS. Host dicek harus satu nama atau alamat: nggak boleh rentang, CIDR,
  broadcast, multicast, atau yang diawali `-` (jadi nggak ada yang masuk ke `ping` sebagai opsi). Paling banyak 50
  sensor, jalan sekali tiap siklus monitor, jadi sensor nggak bisa dipakai buat scan. URL nggak boleh berisi user
  atau password.
- Balasan DNS dibaca sebagai input nggak dipercaya: cuma dari server yang kamu sebut, id acaknya harus cocok, yang
  lain diabaikan sampai batas waktu. Cek yang gagal atau error dihitung "gagal", nggak pernah dikira-kira; waktu yang
  nggak terukur disimpan NULL dan ditampilkan "nggak tersedia". Alert cuma ke channel kamu, cuma waktu status
  berubah. *Tes:* `test_sensors.py`.

**Prometheus `/metrics` dan laporan terjadwal** (`docs/METRICS.md`)

- `/metrics` cuma bisa dibaca dan punya cek `Host` yang sama dengan bagian dashboard lainnya. Di mode bisnis butuh
  login atau `Authorization: Bearer` dengan `WHOSONMYWIFI_METRICS_TOKEN` (dibandingkan dengan waktu tetap; token di
  bawah 24 karakter diabaikan, jadi token lemah nggak bisa membukanya). Isinya jumlah, waktu dan nama sensor, nggak
  pernah MAC atau nama perangkat. Angka yang nggak terukur nggak ditulis, bukan ditulis 0.
- Laporan audit cuma dikirim ke server dan penerima `[email]` kamu, paling banyak sekali per jadwal (dicatat di file
  riwayat), dan pengiriman yang gagal menunggu sejam sebelum dicoba lagi. *Tes:* `test_metrics_report.py`.

**Syslog / SIEM dan ekspor** (`[syslog]`, `wifiwho export`)

- Syslog udp/tcp biasa cuma ke alamat privat, di-resolve sekali dan alamat itu yang dipakai (tanpa DNS rebinding);
  selain itu wajib TLS 1.2+ dengan sertifikat dan namanya dicek.
- Setiap isian dibersihkan, lalu di-escape sesuai formatnya (header dan extension CEF, structured data RFC 5424,
  JSON), jadi nama perangkat nggak bisa menambah isian atau baris log kedua. Kejadian demo ditandai demo. *Tes:*
  `test_siem_audit.py`.

**Laporan audit** (`wifiwho audit`, `export --format csv`)

- Angkanya cuma dari file riwayat. Laporan berisi nama, IP dan MAC dan ditulis dengan mode 0600 (juga kalau
  file-nya sudah ada). Sel CSV yang bisa jadi rumus diberi `'` di depan. Penulis PDF meng-escape teks dan nggak
  menulis script, link, form atau file sisipan. *Tes:* `test_siem_audit.py`.

**Container** (`Dockerfile`, `compose.yaml`)

- Jalan sebagai uid 10001, bukan root; Compose menambah filesystem root read-only, `cap_drop: ALL`,
  `no-new-privileges` dan `/tmp` tmpfs. Volume data bermode 0700 dan `./config` di-mount read-only. `.env`, kunci,
  database dan laporan dijauhkan dari image lewat `.dockerignore`. CI mem-build image dan menjalankannya begini.

**Login mode bisnis** (`wifiwho web --business`; mode rumah tanpa login)

- Password: 10 sampai 1.024 karakter, cuma disimpan sebagai hash scrypt (N=2^15, r=8, p=1, salt acak 16 byte),
  atau argon2id kalau `argon2-cffi` terpasang. Hash dibandingkan dalam waktu konstan. Hash dengan pengaturan yang
  lebih lemah atau di luar batas ditolak. Bcrypt nggak dipakai karena butuh paket tambahan di tiap instalasi.
- `users.json` dan `audit.log` dibuat cuma bisa dibaca user kamu (Linux, macOS). `users.json` yang rusak menghentikan
  semua login, bukan membiarkan siapa pun masuk.
- Nama user salah dan password salah dapat jawaban yang sama dan makan waktu kurang lebih sama.
- Lima kali gagal untuk satu akun menguncinya lima menit.
- Sesi: id acak 256-bit baru di tiap login (tanpa session fixation), di cookie `HttpOnly` dan `SameSite=Strict`,
  berakhir setelah 2 jam nggak dipakai, total 12 jam, keluar, atau dashboard di-restart. Menghapus akun, mengganti
  peran atau reset password langsung berlaku untuk sesi yang sedang terbuka.
- CSRF: tiap POST, termasuk login, juga butuh token acak dari halaman di header, yang nggak bisa dibaca website lain.
- Viewer nggak bisa kasih nama perangkat; server mengecek peran di tiap request, bukan cuma di halaman.
- Log audit mencatat login, gagal login, akun terkunci, keluar, ganti nama, scan ulang dan perubahan akun, dengan
  waktu, user dan alamat klien. Nggak pernah password.
- Mode bisnis saja nggak membuka dashboard ke jaringan; untuk itu butuh `--lan` dengan HTTPS (di atas).
- Paling banyak dua pengecekan password jalan bersamaan, dan tabel sesi dan percobaan gagal ada batas ukurannya,
  jadi banjir percobaan login nggak bisa menghabiskan memori.
- *Tes:* `test_auth.py` (35 tes).

**Rahasia dan privasi**

- Rahasia router, SMTP, Telegram dan webhook cuma dari environment variable. File config menolak key yang namanya
  mirip password, token atau secret. Rahasia nggak ditulis ke disk atau log, dan token Telegram nggak pernah muncul
  di pesan error.
- Fitur AI (mati secara default) cuma mengirim merek, hostname, port terbuka dan bagian akhir IP. Nggak pernah MAC
  atau IP lengkap.
- Rapor WiFi nggak berisi IP, MAC, nama atau label.
- Semua yang lain (label, riwayat, pengaturan) tersimpan di file lokal di komputer kamu.

**File**

- File state ditulis secara atomik. File state yang rusak disimpan salinannya, bukan ditimpa. Contoh config nggak
  pernah ditimpa.

**Pengecekan otomatis di tiap push (GitHub Actions)**

- Tes di Ubuntu, macOS dan Windows dengan Python 3.9 sampai 3.13, plus laporan coverage tes.
- Lint termasuk aturan keamanan bandit (`ruff`, set aturan `S`), dan type check (`mypy`).
- CodeQL untuk Python, JavaScript dan workflow-nya sendiri (juga mingguan).
- Audit dependensi: `pip-audit` untuk extra AI opsional dan alat dev, `npm audit` untuk video promo. Alatnya sendiri
  nggak punya dependensi runtime.
- Scan rahasia di seluruh riwayat git (`gitleaks`). Dependabot menjaga action dan paket tetap terbaru.

**Hasil review 2026-11-28**

- Diperbaiki: celah injeksi notifikasi Windows/macOS di atas; kode escape terminal di nama perangkat; dashboard
  yang menerima panjang negatif atau bukan angka atau body JSON yang bukan objek (crash, tanpa kebocoran data);
  token dibandingkan pakai `!=` bukan waktu konstan; header anti clickjacking belum ada; file state rusak yang
  tertimpa; traceback di folder yang nggak bisa ditulis dan di konsol yang nggak bisa menampilkan karakter tertentu;
  nilai opsi di luar batas; URL non-http dari environment variable.
- Diperbaiki di update deteksi: `update-oui` menampilkan traceback kalau download-nya nggak lengkap dan pesannya cuma
  bahasa Inggris; nama merek dari download belum dibersihkan; download-nya belum dibatasi ukurannya.
- Ditemukan waktu membuat login, diperbaiki sebelum rilis: banyak percobaan login sekaligus masing-masing bisa
  memakai 32 MB untuk hashing; catatan percobaan gagal dan sesi bisa bertambah tanpa batas.
- `npm audit` untuk `promo/`: 0 celah yang diketahui. Pencarian manual di seluruh riwayat git untuk key, token dan
  email pribadi: nggak ada (cuma contoh password di panduan MikroTik).

**Hasil review tahap 5 (tampilan dashboard, kamar, jalur, riwayat, `--lan`)**

- Diperbaiki: catatan scan sebelumnya di file state nggak dibaca lagi setelah restart, jadi semua perangkat kelihatan
  baru di scan pertama sesudahnya (dan "hilang" nggak bisa terdeteksi). Ketemu waktu menambah fitur kamar.
- Diperbaiki sebelum rilis: tampilan jalur menganggap alamat dokumentasi sebagai privat; nama kamar yang diedit
  manual belum dibersihkan; dengan `--lan`, klien yang buka koneksi tanpa kirim apa-apa bisa menahan server waktu
  handshake TLS (sekarang per koneksi dengan batas waktu, plus batas jumlah koneksi).
- `.gitignore` sekarang menahan file `.env`, key, sertifikat, database lokal, akun dan log, dan
  [`.env.example`](.env.example) berisi daftar pengaturannya. Seluruh riwayat git dicari lagi untuk key, token,
  private key dan file rahasia: nggak ada.

**Hasil review tahap 6 (multi-lokasi, tampilan Lokasi, mengenali router/ONT)**

- Diperbaiki sebelum rilis: laporan JSON yang bersarang sangat dalam memicu error yang nggak ditangkap server
  (permintaannya gagal dengan traceback, bukan 400 yang rapi; nggak ada data yang bocor); sebuah perangkat bisa
  menahan pelacakan jalur dengan mengirim halamannya satu byte demi satu byte (sekarang total maksimal 6 detik);
  pola pembaca halaman bisa dibikin lambat oleh halaman dengan spasi panjang atau banyak `<title>` tanpa penutup
  (sekarang dibatasi); pembatasan token salah bisa ikut memblokir agen yang benar dari alamat yang sama (sekarang
  token yang benar selalu boleh masuk).
- Awalnya identifikasi menghubungi semua hop privat di jalur; hop privat setelah modem biasanya milik ISP, jadi
  sekarang berhenti di perangkat tepat setelah router kamu.

**Hasil review tahap 7 (SNMP, syslog/SIEM, ekspor, laporan audit, container)**

- Diperbaiki sebelum rilis: aliran paket dari alamat lain bisa bikin pembacaan SNMP menunggu lewat batas 30
  detiknya; switch bisa mengirim angka raksasa (sekarang ditolak); syslog biasa mengecek alamat sebuah nama lalu
  mencarinya lagi waktu kirim, jadi nama yang berubah di antaranya bisa sampai ke alamat publik (sekarang di-resolve
  sekali); ekspor yang menimpa file lama mempertahankan izin file itu yang lebih longgar (sekarang selalu 0600).
- Rumus spreadsheet di nama perangkat, injeksi isian CEF/syslog, dan teks PDF yang keluar dari string-nya sudah
  dicoba di tes dan diblokir.

**Hasil review tahap 8 (screenshot, GIF, dokumen)**

- Semua gambar di `docs/img/` direkam dari `--demo` dan dicek manual: nggak ada alamat, nama, MAC atau token
  asli. PNG-nya nggak membawa metadata kamera atau lokasi. Dashboard sekarang menampilkan label demo di header di
  setiap tampilan, bukan cuma di ringkasan.

**Batasan dan yang belum**

- Multi-lokasi: server pusat belum punya daftar IP agen yang diizinkan dan belum mutual TLS; token yang bocor
  membuat orang bisa mengirim scan karangan untuk lokasi itu sampai kamu `rotate`. Agen dan server sebaiknya
  ngobrol lewat VPN atau proxy TLS.
- Pengenalan router/ONT belum dijalankan ke perangkat ISP asli dari sini; lihat docs/TESTING.md.
- Mode bisnis belum punya login dua langkah. Dengan `--lan`, kunci login per akun dan alamat klien, jadi orang yang
  mencoba dari banyak alamat dapat lebih banyak percobaan; pakai password panjang. HSTS nggak dikirim, supaya
  sertifikat self-signed bisa diganti nanti tanpa browser menolak halamannya.
- Kunci login per akun disimpan di memori, jadi ke-reset waktu dashboard di-restart.
- API router di port 8728 mengirim login tanpa enkripsi. Pakai `--router-ssl` (port 8729) kalau bisa.
- Container nggak lagi jalan sebagai root, jadi `ping` di dalamnya butuh `net.ipv4.ping_group_range` di host yang
  mengizinkan; tanpa itu, perangkat cuma ketemu dari tabel ARP. Image-nya di sini cuma di-build tanpa paket apt-nya;
  CI yang mem-build versi aslinya.
- SNMP baru v2c: community lewat LAN tanpa enkripsi. SNMPv3 belum didukung. Belum dites ke switch asli, cuma switch
  palsu.
- ID structured data syslog pakai nomor enterprise contoh dari RFC 5612 (32473), bukan nomor terdaftar. Formatnya
  belum dites ke SIEM asli.
- Laporan audit berisi nama, IP dan MAC; perlakukan sebagai dokumen internal.
- Siapa pun yang bisa login ke komputer yang sama bisa membuka dashboard di `127.0.0.1` selama dashboard-nya jalan.
- Dites di runner CI dan dengan contoh data rekaman. Router, ONT dan jaringan rumah asli dites manual; lihat
  [docs/TESTING.md](docs/TESTING.md).
