"""Optional AI second opinion on what each device is. OFF by default.

Pick a provider with ``--ai <provider>`` or ``WHOSONMYWIFI_AI``:

  anthropic  Claude      pip install "whos-on-my-wifi[anthropic]"   ANTHROPIC_API_KEY
  openai     OpenAI      pip install "whos-on-my-wifi[openai]"      OPENAI_API_KEY
  gemini     Gemini      pip install "whos-on-my-wifi[gemini]"      GEMINI_API_KEY
  ollama     local model (no key, no extra install)                 OLLAMA_HOST (default http://localhost:11434)
  command    any CLI you like, e.g. WHOSONMYWIFI_AI_CMD="claude -p" or "codex exec"

Model override: ``WHOSONMYWIFI_AI_MODEL``.

What is sent: vendor name, hostname, open ports, whether the MAC is private
and the heuristic guess. Never full MAC addresses, never your IPs outside the
last octet. Hostnames can contain people's names; that's why this is opt-in.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import urllib.request

from .classify import DEVICE_TYPES
from .models import Device, safe_text

PROVIDERS = ("anthropic", "openai", "gemini", "ollama", "command")

DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-5",
    "openai": "gpt-5-mini",
    "gemini": "gemini-2.5-flash",
    "ollama": "llama3.2",
}

PROMPT = """You help a person understand which devices are on their own home WiFi.
For each device below, guess what it most likely is. Use only the facts given.
Answer with JSON only, no prose: {{"devices": [{{"id": <id>, "type": <one of {types}>, "guess": "<short guess, e.g. 'Samsung Galaxy phone'>"}}]}}
Devices:
{devices}"""


def build_payload(devices: list[Device]) -> list[dict]:
    rows = []
    for i, d in enumerate(devices):
        rows.append(
            {
                "id": i,
                "host": "." + d.ip.rsplit(".", 1)[-1],
                "vendor": d.vendor or None,
                "hostname": d.hostname or None,
                "open_ports": d.open_ports,
                "private_mac": d.randomized_mac,
                "is_gateway": d.is_gateway,
                "heuristic_guess": d.device_type,
            }
        )
    return rows


def build_prompt(devices: list[Device]) -> str:
    return PROMPT.format(types=", ".join(DEVICE_TYPES), devices=json.dumps(build_payload(devices), indent=1))


def parse_answer(text: str, n: int) -> dict[int, tuple[str, str]]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return {}
    out: dict[int, tuple[str, str]] = {}
    for row in data.get("devices", []):
        try:
            idx = int(row.get("id"))
        except (TypeError, ValueError):
            continue
        dtype = str(row.get("type", "")).lower()
        if 0 <= idx < n:
            out[idx] = (dtype if dtype in DEVICE_TYPES else "", str(row.get("guess", ""))[:80])
    return out


# --- providers -----------------------------------------------------------


def _ask_anthropic(prompt: str, model: str) -> str:
    import anthropic

    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=model,
        max_tokens=4096,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("the model declined this request")
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _ask_openai(prompt: str, model: str) -> str:
    from openai import OpenAI

    client = OpenAI()
    resp = client.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}])
    return resp.choices[0].message.content or ""


def _ask_gemini(prompt: str, model: str) -> str:
    from google import genai

    client = genai.Client()
    return client.models.generate_content(model=model, contents=prompt).text or ""


def _ask_ollama(prompt: str, model: str) -> str:
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
    if not host.startswith(("http://", "https://")):
        if "://" in host:
            raise RuntimeError("OLLAMA_HOST must be an http(s) address")
        host = "http://" + host
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json"}).encode()
    req = urllib.request.Request(f"{host}/api/generate", data=body, headers={"Content-Type": "application/json"})  # noqa: S310
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310 (user-configured local endpoint)
        return json.loads(resp.read().decode()).get("response", "")


def _ask_command(prompt: str, _model: str) -> str:
    cmd = os.environ.get("WHOSONMYWIFI_AI_CMD")
    if not cmd:
        raise RuntimeError("set WHOSONMYWIFI_AI_CMD, e.g. 'claude -p' or 'codex exec'")
    r = subprocess.run(shlex.split(cmd), input=prompt, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200] or f"exit code {r.returncode}")
    return r.stdout


_ASK = {
    "anthropic": _ask_anthropic,
    "openai": _ask_openai,
    "gemini": _ask_gemini,
    "ollama": _ask_ollama,
    "command": _ask_command,
}


def resolve_provider(explicit: str | None) -> str | None:
    p = (explicit or os.environ.get("WHOSONMYWIFI_AI") or "").strip().lower()
    if p in ("", "off", "none", "0", "false"):
        return None
    aliases = {
        "claude": "anthropic",
        "gpt": "openai",
        "chatgpt": "openai",
        "codex": "openai",
        "google": "gemini",
        "local": "ollama",
        "cmd": "command",
    }
    p = aliases.get(p, p)
    if p not in PROVIDERS:
        raise ValueError(f"unknown AI provider {p!r}; pick one of: {', '.join(PROVIDERS)}")
    return p


def enrich(devices: list[Device], provider: str, model: str | None = None) -> int:
    """Fill ``ai_guess`` (and refine unknown types). Returns how many were updated."""
    if not devices:
        return 0
    model = model or os.environ.get("WHOSONMYWIFI_AI_MODEL") or DEFAULT_MODELS.get(provider, "")
    answer = _ASK[provider](build_prompt(devices), model)
    updated = 0
    for idx, (dtype, guess) in parse_answer(answer, len(devices)).items():
        d = devices[idx]
        if guess:
            d.ai_guess = safe_text(guess, 80)
            d.add_evidence("name", guess, "ai", provider)
            updated += 1
        if dtype and d.device_type == "unknown":
            d.device_type = dtype
            d.type_reason = f"AI ({provider})"
            d.type_confidence = "low"  # a language model's guess is a hint, not a measurement
            d.add_evidence("type", dtype, "ai", provider)
    return updated
