from __future__ import annotations

from whosonmywifi import cli, launcher


def test_double_click_opens_the_dashboard():
    assert launcher.launcher_argv([]) == ["web"]


def test_arguments_work_like_the_cli():
    assert launcher.launcher_argv(["scan", "--demo"]) == ["scan", "--demo"]


def test_with_arguments_no_hint_and_no_pause(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(cli, "main", lambda argv: seen.append(argv) or 0)
    assert launcher.main(["--version"], pause=lambda _: (_ for _ in ()).throw(AssertionError("no pause"))) == 0
    assert seen == [["--version"]]
    assert capsys.readouterr().out == ""


def test_double_click_error_keeps_the_window_open(monkeypatch, capsys):
    monkeypatch.setenv("WHOSONMYWIFI_LANG", "id")
    monkeypatch.setattr(cli, "main", lambda argv: 2)
    prompts = []
    assert launcher.main([], pause=prompts.append) == 2
    assert len(prompts) == 1
    assert "dashboard" in capsys.readouterr().out.lower()


def test_double_click_clean_exit_does_not_pause(monkeypatch):
    def stop(argv):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "main", stop)
    assert launcher.main([], pause=lambda _: (_ for _ in ()).throw(AssertionError("no pause"))) == 0
