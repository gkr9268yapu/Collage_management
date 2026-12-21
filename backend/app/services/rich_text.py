"""Formatted answers (bold, lists, double spacing...), as the app's editor writes them.

The format is a JSON list of pieces: {"insert": "some text", "attributes": {"bold": true}}. A paragraph's
settings (list, alignment, spacing...) sit on the line break that ends it. Nothing from the phone is trusted:
only the settings below are kept, everything else is dropped, and only text can be inserted.
"""
import json
import re
from urllib.parse import urlsplit

FONTS = {"Times New Roman", "Arial", "Calibri", "Cambria", "Georgia", "Courier New"}  # none = the app's own
MAX_JSON = 1_000_000
MAX_PIECES = 20_000


class BadFormat(ValueError):
    pass


def _flag(v):
    return True if v is True else None


def _one_of(*allowed):
    return lambda v: v if not isinstance(v, bool) and isinstance(v, (str, int, float)) and v in allowed else None


def _between(low, high):
    return lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high else None


def _color(v):
    return v if isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v) else None


def _link(v):
    if not isinstance(v, str) or len(v) > 2000:
        return None
    try:
        parts = urlsplit(v)
    except ValueError:
        return None
    return v if parts.scheme in ("http", "https") and parts.netloc or parts.scheme == "mailto" else None


TEXT_RULES = {"bold": _flag, "italic": _flag, "underline": _flag, "strike": _flag,
              "font": _one_of(*FONTS), "size": _between(6, 96), "link": _link,
              "color": _color, "background": _color, "script": _one_of("sub", "super")}
LINE_RULES = {"list": _one_of("bullet", "ordered"), "align": _one_of("center", "right", "justify"),
              "indent": _one_of(1, 2, 3, 4, 5, 6, 7, 8), "line-height": _between(0.8, 4),
              "header": _one_of(1, 2, 3), "hanging": _flag, "first-line": _flag}


def _kept(attributes, rules) -> dict:
    if not isinstance(attributes, dict):
        return {}
    found = {k: rule(attributes[k]) for k, rule in rules.items() if k in attributes}
    return {k: v for k, v in found.items() if v is not None}


def clean(raw: str) -> tuple[str, str | None]:
    """-> (the plain words, the checked format as JSON; None when nothing is formatted)."""
    if len(raw) > MAX_JSON:
        raise BadFormat("The answer is too long")
    try:
        pieces = json.loads(raw)
    except (ValueError, RecursionError):
        raise BadFormat("The answer's formatting can't be read") from None
    if not isinstance(pieces, list) or len(pieces) > MAX_PIECES:
        raise BadFormat("The answer's formatting can't be read")

    out: list[dict] = []

    def add(text: str, attributes: dict) -> None:
        if out and out[-1].get("attributes", {}) == attributes:
            out[-1]["insert"] += text
        else:
            out.append({"insert": text, "attributes": attributes} if attributes else {"insert": text})

    for piece in pieces:
        if not isinstance(piece, dict) or not isinstance(piece.get("insert"), str):
            raise BadFormat("An answer can contain only text; attach pictures as files")
        attributes = piece.get("attributes")
        in_text, in_line = _kept(attributes, TEXT_RULES), _kept(attributes, LINE_RULES)
        for i, words in enumerate(piece["insert"].replace("\r\n", "\n").replace("\r", "\n").split("\n")):
            if i:
                add("\n", in_line)
            if words:
                add(words, in_text)
    plain = "".join(p["insert"] for p in out)
    if not plain.strip():
        return "", None
    if not plain.endswith("\n"):
        add("\n", {})
    formatted = any("attributes" in p for p in out)
    return plain.strip(), json.dumps(out, ensure_ascii=False) if formatted else None
