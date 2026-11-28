# Contributing to Who's On My WiFi

Thanks for wanting to help! 🎉 Issues and pull requests are welcome in **English or Bahasa Indonesia**.

> 🇮🇩 Ringkasnya: fork, bikin branch, ubah, jalankan `pytest` dan `ruff check .`, lalu buka PR.
> Paling gampang mulai dari [nambah fingerprint perangkat](#add-a-device-fingerprint) (cukup satu baris JSON)
> atau ambil salah satu [good first issue](docs/GOOD_FIRST_ISSUES.md).

## Ground rules

These two rules are not up for debate, and PRs that break them won't be merged:

1. **Own network only.** The tool scans the network the computer is on right now, private home ranges only.
   No option to scan an arbitrary IP range, no internet-wide scanning.
2. **Look, don't touch.** No attacks, deauth, kicking or blocking devices, password guessing, traffic
   interception, or anything that changes a router's configuration. Router plugins are read-only.

Also:

- **No fake numbers.** If we can't measure something (like bandwidth without a router plugin), we say so.
- **Every user-facing string exists in English and Bahasa Indonesia.** Tests check this.
- **Zero runtime dependencies.** The core uses the Python standard library only. Optional extras (AI SDKs) are fine.
- Be kind. See the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

```bash
git clone https://github.com/mansgaming712-hue/-Who-on-my-wifi
cd whos-on-my-wifi
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

pytest              # run the tests
ruff check .        # lint
ruff format .       # format
wifiwho web --demo  # see the dashboard with fake devices, no scan needed
```

Use `--demo` for any UI work. It needs no network and always shows the same 13 fake devices.

## Add a device fingerprint

The fastest way to make the tool smarter. Rules live in
[`src/whosonmywifi/data/fingerprints.json`](src/whosonmywifi/data/fingerprints.json):

```json
{"id": "xiaomi-mi-box", "type": "media", "vendor": ["Xiaomi"], "ports": [8008], "hostname": ["^mibox", "mi-box"], "weight": 2, "note": "Xiaomi Mi Box / Mi TV Stick"}
```

| Field | Meaning |
|---|---|
| `id` | short unique name, kebab-case |
| `type` | one of `router ap phone tablet computer tv media speaker iot camera printer console nas` |
| `vendor` | list of substrings of the vendor name (case-insensitive), as shown in the table's Vendor column |
| `ports` | list of TCP ports that suggest this type (only ports from `COMMON_PORTS` in `discover.py` are checked) |
| `hostname` | list of regular expressions matched against the device name (case-insensitive) |
| `dhcp_class` | optional, regular expressions matched against the DHCP vendor class (option 60, e.g. `android-dhcp-14`, `MSFT 5.0`). Only known when a router plugin reads the leases |
| `weight` | 1 to 3. How sure the rule is |
| `note` | optional, what the rule is for |

Scoring: hostname match = 3 × weight, DHCP class match = 3 × weight, port match = 2 × weight, vendor match = 1 × weight. Every rule that matches
adds points to its type, and the type with the most points wins.

Steps:

1. Run `wifiwho scan --json` on your own network and find the device. Note its `vendor`, `hostname` and `open_ports`.
   **Don't paste MAC addresses or full IPs into issues or PRs.**
2. Add or extend a rule. Prefer extending an existing rule if it's the same kind of device.
3. Add a case to `tests/test_classify.py` with a made-up device that should match.
4. Run `pytest`, open a PR. Done!

You can also test a rule privately first: put a file with the same format (`{"rules": [...]}`) in your config folder
as `fingerprints.json` (`~/.config/whos-on-my-wifi/` on Linux). Your rules are checked before the built-in ones.

## Add a language

Bahasa Indonesia and English are built in. To add another one (say Javanese `jv` or Malay `ms`):

1. `src/whosonmywifi/i18n.py`: add the code to `SUPPORTED` and a full copy of `STRINGS["en"]` under the new code.
   Keep the `{placeholders}` exactly the same.
2. `src/whosonmywifi/static/index.html`: add the language to the `WEB` object and a button to the `#langseg` toggle.
3. `src/whosonmywifi/report.py`: add it to `TEXT`.
4. `src/whosonmywifi/cli.py`: add it to the `--lang` choices.
5. `tests/test_i18n.py`: extend the checks so every key exists in the new language too.
6. Add a `README.<code>.md` if you like, and link it at the top of the other READMEs.

## Add a router plugin

See [docs/ROUTER_PLUGINS.md](docs/ROUTER_PLUGINS.md). Short version: subclass `RouterSource`, return a `RouterData`,
stay read-only, and test it against a fake server (look at `tests/test_mikrotik.py`).

## Pull request checklist

- [ ] `pytest` passes and `ruff check .` is clean
- [ ] New user-facing text is in both English and Bahasa Indonesia
- [ ] Nothing scans outside the current network, nothing changes a router, no fake numbers
- [ ] No real MAC addresses, public IPs, passwords or API keys in code, tests, screenshots or the PR text
- [ ] Docs updated if behaviour changed (both READMEs if it's in the README)

## Reporting security problems

Please don't open a public issue. See [SECURITY.md](SECURITY.md).
