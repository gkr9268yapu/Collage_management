"""Writes portal/src/lib/types.ts from the API's own description, so the website's code is checked
against the real answers of the server. Run it after changing a schema (tests/test_portal.py reminds you):

    .\\.venv\\Scripts\\python.exe -m scripts.portal_types
"""
from pathlib import Path

from app.main import app

OUT = Path(__file__).resolve().parents[2] / "portal" / "src" / "lib" / "types.ts"
_REQUEST = ("In", "Update", "Create")  # what the page sends: optional fields may be left out


def _type(s: dict) -> str:
    if "$ref" in s:
        return s["$ref"].split("/")[-1]
    if "anyOf" in s:
        return " | ".join(dict.fromkeys(_type(x) for x in s["anyOf"]))
    if "enum" in s:
        return " | ".join(f"'{v}'" for v in s["enum"])
    if "const" in s:
        return f"'{s['const']}'"
    kind = s.get("type")
    if kind == "array":
        inner = _type(s.get("items", {}))
        return f"({inner})[]" if "|" in inner else f"{inner}[]"
    if kind == "object":
        extra = s.get("additionalProperties")
        return f"Record<string, {_type(extra) if isinstance(extra, dict) else 'unknown'}>"
    return {"integer": "number", "number": "number", "string": "string", "boolean": "boolean",
            "null": "null"}.get(kind, "unknown")


def text() -> str:
    lines = ["// Made by backend/scripts/portal_types.py from the server's schemas. Don't edit by hand."]
    schemas = app.openapi()["components"]["schemas"]
    for name in sorted(schemas):
        if name.startswith("Body_") or name.endswith("ValidationError"):
            continue
        s, optional = schemas[name], name.endswith(_REQUEST)
        lines.append(f"export interface {name} {{")
        for key, value in s.get("properties", {}).items():
            mark = "?" if optional and key not in s.get("required", []) else ""
            lines.append(f"  {key}{mark}: {_type(value)}")
        lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text(), encoding="utf-8", newline="\n")
    print(f"Written: {OUT}")
