"""Brand values for places a browser cannot style: email, the app manifest and self-contained documents."""
from __future__ import annotations
import re
from functools import lru_cache
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "static" / "css"


@lru_cache(maxsize=None)
def _light() -> dict[str, str]:
    text = (CSS / "tokens.css").read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S).split("[data-theme='dark']")[0]
    return dict(re.findall(r"--tn-([\w-]+):\s*([^;]+);", text))


def token(name: str) -> str:
    """The final light-theme value of a token, for example ``token("bg-chrome")``."""
    value = _light()[name]
    while (m := re.fullmatch(r"var\(--tn-([\w-]+)\)", value)):
        value = _light()[m.group(1)]
    return value


@lru_cache(maxsize=None)
def document_css() -> str:
    """Tokens, fonts and the A4 rules in one block, so a saved document keeps its look."""
    return "\n".join((CSS / f).read_text(encoding="utf-8") for f in ("tokens.css", "fonts.css", "print.css"))
