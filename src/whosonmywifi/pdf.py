"""A tiny PDF writer for the audit report: text, filled boxes and lines on A4 pages. Standard library only.

It uses the 14 standard PDF fonts (Helvetica), so no font files are embedded and the file stays small. Those fonts
only cover Western European characters: anything else is shown as "?". There is no JavaScript, no links, no forms
and no external references in the output.
"""

from __future__ import annotations

import zlib

A4 = (595.0, 842.0)
# Advance widths of Helvetica in 1/1000 em (from its AFM metrics), grouped; other characters count as 556.
_W = {}
for _chars, _w in (
    ("ijl'|", 222), (" .,:;!/[]()ftI-", 278), ("r", 333), ("\"*", 389), ("cksvxyz", 500),
    ("abdeghnopqu0123456789$#_?LTFZ", 556), ("ABEKPSVXY&", 667), ("CDHNRUw", 722), ("GOQ", 778), ("mM", 833), ("%", 889),
    ("@W", 1015),
):  # fmt: skip
    _W.update(dict.fromkeys(_chars, _w))


def text_width(text: str, size: float, bold: bool = False) -> float:
    w = sum(_W.get(c, 556) for c in text)
    return w * size / 1000 * (1.06 if bold else 1.0)


def fit(text: str, size: float, width: float, bold: bool = False) -> str:
    """Cut ``text`` so it fits ``width`` points, ending in "..." when cut."""
    if text_width(text, size, bold) <= width:
        return text
    while text and text_width(text + "...", size, bold) > width:
        text = text[:-1]
    return text.rstrip() + "..." if text else ""


def _esc(text: str) -> bytes:
    raw = text.encode("cp1252", "replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)").replace(b"\r", b" ").replace(b"\n", b" ")


def _rgb(color: tuple[float, float, float]) -> str:
    return " ".join(f"{c:.3f}" for c in color)


class Page:
    def __init__(self) -> None:
        self.ops: list[bytes] = []

    def text(self, x: float, y: float, text: str, size: float = 9, bold: bool = False, color=(0.1, 0.12, 0.15)) -> None:
        font = "F2" if bold else "F1"
        self.ops.append(f"BT {_rgb(color)} rg /{font} {size:.1f} Tf {x:.2f} {y:.2f} Td (".encode() + _esc(text) + b") Tj ET")

    def rect(self, x: float, y: float, w: float, h: float, color=(0.95, 0.96, 0.97)) -> None:
        self.ops.append(f"{_rgb(color)} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f".encode())

    def line(self, x1: float, y1: float, x2: float, y2: float, color=(0.85, 0.87, 0.9), width: float = 0.5) -> None:
        self.ops.append(f"{_rgb(color)} RG {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S".encode())


class Document:
    def __init__(self, title: str = "") -> None:
        self.pages: list[Page] = []
        self.title = title

    def page(self) -> Page:
        p = Page()
        self.pages.append(p)
        return p

    def write(self) -> bytes:
        objs: list[bytes] = []

        def add(body: bytes) -> int:
            objs.append(body)
            return len(objs)

        catalog = add(b"")  # filled in below
        pages_id = add(b"")
        f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        kids = []
        for p in self.pages or [Page()]:
            data = zlib.compress(b"\n".join(p.ops))
            content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
            kids.append(
                add(
                    b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >>"
                    b" /Contents %d 0 R >>" % (pages_id, int(A4[0]), int(A4[1]), f1, f2, content)
                )
            )
        objs[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id
        objs[pages_id - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
        info = add(b"<< /Title (" + _esc(self.title) + b") /Producer (whos-on-my-wifi) >>")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, body in enumerate(objs, 1):
            offsets.append(len(out))
            out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
        out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objs) + 1,
            catalog,
            info,
            xref,
        )
        return bytes(out)
