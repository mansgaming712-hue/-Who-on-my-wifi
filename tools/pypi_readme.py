"""Rewrite README.md for PyPI: relative links and images become absolute GitHub URLs pinned to the release tag.

GitHub shows relative paths fine, but PyPI can't, so screenshots and doc links would break on the project page.
Run in the release workflow before `python -m build`:

    python tools/pypi_readme.py README.md --repo owner/name --ref v1.2.3
"""

from __future__ import annotations

import argparse
import re

_MD_LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")
_HTML_ATTR = re.compile(r"""\b(src|href)=(["'])([^"']+)\2""")


def _relative(target: str) -> bool:
    return not re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", target, re.IGNORECASE)


def absolute(target: str, repo: str, ref: str, image: bool) -> str:
    if not _relative(target):
        return target
    path = target[2:] if target.startswith("./") else target.lstrip("/")
    if image:
        return f"https://raw.githubusercontent.com/{repo}/{ref}/{path}"
    return f"https://github.com/{repo}/blob/{ref}/{path}"


def rewrite(text: str, repo: str, ref: str) -> str:
    def md(m: re.Match[str]) -> str:
        bang, label, target = m.groups()
        return f"{bang}[{label}]({absolute(target, repo, ref, image=bool(bang))})"

    def html(m: re.Match[str]) -> str:
        attr, quote, target = m.groups()
        return f"{attr}={quote}{absolute(target, repo, ref, image=attr == 'src')}{quote}"

    return _HTML_ATTR.sub(html, _MD_LINK.sub(md, text))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("path")
    p.add_argument("--repo", required=True, help="owner/name on GitHub")
    p.add_argument("--ref", required=True, help="tag or commit the links point at")
    a = p.parse_args(argv)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repo) or not re.fullmatch(r"[\w./-]+", a.ref):
        p.error("repo must be owner/name and ref a tag or commit")
    with open(a.path, encoding="utf-8") as f:
        text = f.read()
    with open(a.path, "w", encoding="utf-8", newline="\n") as f:
        f.write(rewrite(text, a.repo, a.ref))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
