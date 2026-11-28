import json
import urllib.request

import pytest

from whosonmywifi import ai
from whosonmywifi.cli import main
from whosonmywifi.demo import demo_result
from whosonmywifi.i18n import T
from whosonmywifi.render import render_table
from whosonmywifi.report import grade, report_svg


def test_demo_scan_json(capsys):
    assert main(["scan", "--demo", "--json", "--lang", "en"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["demo"] is True and len(data["devices"]) >= 10
    assert {d["device_type"] for d in data["devices"]} >= {"router", "phone", "tv", "camera"}


@pytest.mark.parametrize("lang,word", [("en", "Phone"), ("id", "HP")])
def test_table_is_translated(lang, word):
    out = render_table(demo_result(lang, seed=1), T(lang), color=False, emoji=False)
    assert word in out


def test_lang_flag_before_subcommand(capsys):
    assert main(["--lang", "id", "scan", "--demo", "--no-color"]) == 0
    assert "Mode demo" in capsys.readouterr().out


def test_known_add_list_remove(capsys):
    assert main(["known", "add", "AA-BB-CC-DD-EE-01", "HP", "Mama", "--lang", "en"]) == 0
    assert main(["known", "list"]) == 0
    assert "aa:bb:cc:dd:ee:01  HP Mama" in capsys.readouterr().out
    assert main(["known", "add", "nope", "x"]) == 2
    assert main(["known", "remove", "aa:bb:cc:dd:ee:01"]) == 0


def test_report_svg_has_no_private_data():
    res = demo_result("en", seed=3)
    svg = report_svg(res, T("en"))
    assert svg.startswith("<svg") and "Report Card" in svg
    for d in res.devices:
        assert d.ip not in svg and d.mac not in svg
        if d.hostname:
            assert d.hostname not in svg


def test_grade_scale():
    assert [grade(0, 0), grade(1, 0), grade(3, 0), grade(1, 2), grade(9, 0)] == ["A", "B", "C", "D", "F"]


def test_report_command(tmp_path):
    out = tmp_path / "card.svg"
    assert main(["report", "--demo", "-o", str(out), "--lang", "id"]) == 0
    assert "Rapor WiFi" in out.read_text(encoding="utf-8")


def test_ai_off_by_default_and_aliases(monkeypatch):
    assert ai.resolve_provider(None) is None
    assert ai.resolve_provider("claude") == "anthropic"
    assert ai.resolve_provider("codex") == "openai"
    monkeypatch.setenv("WHOSONMYWIFI_AI", "ollama")
    assert ai.resolve_provider(None) == "ollama"
    with pytest.raises(ValueError):
        ai.resolve_provider("skynet")


def test_ai_prompt_never_contains_macs_or_full_ips():
    devs = demo_result("en", seed=2).devices
    prompt = ai.build_prompt(devs)
    for d in devs:
        assert d.mac not in prompt and d.ip not in prompt


def test_ai_enrich_with_fake_command(monkeypatch, tmp_path):
    script = tmp_path / "fake_ai.py"
    script.write_text(
        'import sys; sys.stdin.read(); print(\'{"devices": [{"id": 0, "type": "router", "guess": "MikroTik hAP ax2"}]}\')'
    )
    import sys

    monkeypatch.setenv("WHOSONMYWIFI_AI_CMD", f'"{sys.executable}" "{script}"')
    devs = demo_result("en", seed=2).devices
    assert ai.enrich(devs, "command") == 1
    assert devs[0].ai_guess == "MikroTik hAP ax2"


def test_parse_answer_is_defensive():
    assert ai.parse_answer("no json here", 3) == {}
    assert ai.parse_answer('```json\n{"devices":[{"id":9,"type":"tv"},{"id":1,"type":"toaster","guess":"x"}]}\n```', 3) == {
        1: ("", "x")
    }


def _req(url, method="GET", headers=None, body=None):
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=body)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_web_dashboard_demo():
    from whosonmywifi.web import Dashboard, serve

    dash = Dashboard(lambda: demo_result("en", seed=1), None, None, interval=0)
    httpd, url = serve(dash, port=0, open_browser=False)
    import threading
    import time

    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        for _ in range(50):
            if dash.result:
                break
            time.sleep(0.05)
        code, body = _req(url)
        assert code == 200 and b"Who's On My WiFi" in body and dash.token.encode() in body
        code, body = _req(url + "api/state")
        state = json.loads(body)
        assert state["result"]["demo"] and "id" in state["strings"]
        code, body = _req(url + "api/report.svg?lang=id")
        assert code == 200 and b"Rapor WiFi" in body
        # POST without the page token is rejected (stops other websites from poking the API)
        code, _ = _req(url + "api/scan", "POST", {"Content-Type": "application/json"}, b"{}")
        assert code == 403
        code, _ = _req(url + "api/scan", "POST", {"X-Token": dash.token}, b"{}")
        assert code == 200
        # DNS-rebinding guard
        code, _ = _req(url + "api/state", headers={"Host": "evil.example"})
        assert code == 403
    finally:
        httpd.shutdown()
