import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never touch the real user config dir in tests."""
    monkeypatch.setenv("WHOSONMYWIFI_HOME", str(tmp_path / "home"))
    for var in ("WHOSONMYWIFI_LANG", "WHOSONMYWIFI_AI", "LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.delenv(var, raising=False)
    from whosonmywifi import classify, oui

    oui._table.cache_clear()
    classify.load_rules.cache_clear()
    yield
