#!/usr/bin/env python3
"""Fail when a colour value is written outside static/css/tokens.css.

Checked: all CSS, JS, HTML and the manifest under static/, and all Python in tnhr/. Image files are not checked:
an .svg icon cannot read a style sheet."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COLOUR = re.compile(r"(?<![&\w/])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b|\b(?:rgba?|hsla?|oklch|oklab)\([^)$]*\)")


def problems() -> list[str]:
    files = [p for p in (ROOT / "static").rglob("*") if p.suffix in (".css", ".js", ".html", ".webmanifest") and p.name != "tokens.css"]
    out = []
    for path in sorted(files + list((ROOT / "tnhr").glob("*.py"))):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            out += [f"{path.relative_to(ROOT)}:{n}: {m.group(0)}" for m in COLOUR.finditer(line)]
    return out


if __name__ == "__main__":
    found = problems()
    print("\n".join(found) or "No colour values outside tokens.css")
    sys.exit(bool(found))
