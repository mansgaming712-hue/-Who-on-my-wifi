import pytest

from whosonmywifi.i18n import STRINGS, T, detect_lang


def test_every_key_translated():
    assert set(STRINGS["en"]) == set(STRINGS["id"]), "en and id must have the same keys"


def test_placeholders_match():
    import string

    fmt = string.Formatter()
    for key, en in STRINGS["en"].items():
        a = {f for _, f, _, _ in fmt.parse(en) if f}
        b = {f for _, f, _, _ in fmt.parse(STRINGS["id"][key]) if f}
        assert a == b, key


@pytest.mark.parametrize(
    "env,expected",
    [
        ("id_ID.UTF-8", "id"),
        ("in_ID", "id"),
        ("en_US.UTF-8", "en"),
        ("ja_JP.UTF-8", "en"),
        ("C", "en"),
    ],
)
def test_detect_from_env(monkeypatch, env, expected):
    monkeypatch.setenv("LANG", env)
    monkeypatch.setattr("whosonmywifi.i18n.locale.getlocale", lambda: (None, None))
    assert detect_lang() == expected


def test_explicit_wins(monkeypatch):
    monkeypatch.setenv("LANG", "id_ID.UTF-8")
    assert detect_lang("en") == "en"
    monkeypatch.setenv("WHOSONMYWIFI_LANG", "en")
    assert detect_lang() == "en"


def test_translator_fallback():
    t = T("id")
    assert t("t_phone") == "HP"
    assert t("missing_key") == "missing_key"
    assert T("xx").lang == "en"


def test_dashboard_strings_translated():
    import re
    from importlib import resources

    html = (resources.files("whosonmywifi") / "static" / "index.html").read_text(encoding="utf-8")
    block = html.split("const WEB = {", 1)[1].split("};", 1)[0]
    en_part, id_part = block.split("\n  id:", 1)
    keys = lambda part: set(re.findall(r"\b(w_\w+):", part))  # noqa: E731
    assert keys(en_part) and keys(en_part) == keys(id_part)


def test_report_card_strings_translated():
    from whosonmywifi.report import TEXT

    assert set(TEXT["en"]) == set(TEXT["id"])
    assert set(TEXT["en"]["verdict"]) == set(TEXT["id"]["verdict"])
