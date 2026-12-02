"""
property of its own component, or carries its reason on the same line.

    python tools/screens_literals.py            prints every unnamed geometry figure and their count

A geometry line sets a position, a size, a gap, a margin or a padding. A figure on it is unnamed when it is a bare
number other than 0, 1 or 2 (a hairline, a half, a pair of edges) that is not inside a token name. A line names its
reason with a trailing comment that starts "// px:" (for example "// px: the 4 px inset of AeMenu's items"), or is a
named readonly property ("readonly property int rowH: 36") whose name is the reason.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted((ROOT / "ui" / "qml" / "screens").glob("*.qml")) + [ROOT / "ui" / "qml" / "Main.qml"]
GEOMETRY = re.compile(r"^\s*(?:[A-Za-z]+\s*\{\s*)?(?:[a-z][A-Za-z]*;\s*)*"
                      r"(x|y|width|height|spacing|implicitWidth|implicitHeight|minimumWidth|minimumHeight|leftPadding|rightPadding|"
                      r"topPadding|bottomPadding|radius|anchors\.(?:margins|leftMargin|rightMargin|topMargin|bottomMargin))\s*:")
PROP_FIGURE = re.compile(r"\b(x|y|width|height|spacing|leftPadding|rightPadding|radius|anchors\.\w*[Mm]argins?)\s*:\s*([^;}\n]*)")
NUMBER = re.compile(r"(?<![\w.#])(\d+(?:\.\d+)?)(?![\w.])")
NAMED = re.compile(r"^\s*readonly property (?:int|real) \w+\s*:")


def unnamed(path: Path):
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = line.split("//")[0]
        if "// px:" in line or NAMED.match(line):
            continue
        for m in PROP_FIGURE.finditer(code):
            expr = m.group(2)
            expr = re.sub(r"\"[^\"]*\"", "", expr)              # words are not geometry
            for f in NUMBER.findall(expr):
                if float(f) > 2:
                    out.append((path.name, n, m.group(1), f, line.strip()[:120]))
    return out


def scan():
    rows = []
    for p in FILES:
        rows += unnamed(p)
    return rows


if __name__ == "__main__":
    rows = scan()
    for r in rows:
        print("%s:%d %s %s  %s" % r)
    print(len(rows), "unnamed geometry figures")
    sys.exit(1 if rows else 0)
