from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("pypi_readme", Path(__file__).parents[1] / "tools" / "pypi_readme.py")
assert _spec and _spec.loader
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)

R, REF = "owner/whos-on-my-wifi", "v1.2.3"


def test_images_point_at_raw_files_for_the_tag():
    out = pr.rewrite('<img src="docs/img/demo.gif" alt="x"> ![a](./docs/img/a.png)', R, REF)
    assert 'src="https://raw.githubusercontent.com/owner/whos-on-my-wifi/v1.2.3/docs/img/demo.gif"' in out
    assert "![a](https://raw.githubusercontent.com/owner/whos-on-my-wifi/v1.2.3/docs/img/a.png)" in out


def test_doc_links_point_at_the_tagged_page():
    out = pr.rewrite("[Security](SECURITY.md) and <a href='docs/MIKROTIK.md'>m</a>", R, REF)
    assert "[Security](https://github.com/owner/whos-on-my-wifi/blob/v1.2.3/SECURITY.md)" in out
    assert "href='https://github.com/owner/whos-on-my-wifi/blob/v1.2.3/docs/MIKROTIK.md'" in out


@pytest.mark.parametrize("target", ["https://example.com/x", "#install", "mailto:a@example.com", "//cdn.example/x"])
def test_absolute_links_and_anchors_are_kept(target):
    assert pr.rewrite(f"[x]({target})", R, REF) == f"[x]({target})"


def test_the_real_readme_has_no_relative_links_left():
    text = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    out = pr.rewrite(text, R, REF)
    for m in pr._MD_LINK.finditer(out):
        assert not pr._relative(m.group(3)) or m.group(3).startswith("#")
    for m in pr._HTML_ATTR.finditer(out):
        assert not pr._relative(m.group(3)) or m.group(3).startswith("#")


def test_main_rejects_odd_repo_names(tmp_path):
    f = tmp_path / "R.md"
    f.write_text("[a](b.md)", encoding="utf-8")
    with pytest.raises(SystemExit):
        pr.main([str(f), "--repo", "not a repo", "--ref", "v1"])
    assert pr.main([str(f), "--repo", R, "--ref", REF]) == 0
    assert "blob/v1.2.3/b.md" in f.read_text(encoding="utf-8")
