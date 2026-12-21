"""Reads a Word file (.docx) into the pieces a formatted answer is made of (see rich_text.py).

A .docx is a zip with XML files inside. Word works out how a letter looks in layers: the document's
defaults, then the paragraph's style (and the styles it is based on), then the letter style, then what was
set by hand. We do the same. Pictures, headers, footnotes and page layout are left out; a table becomes lines.
"""
import io
import re
import zipfile
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
MAX_PART = 30 * 1024 * 1024  # unzipped size of one XML file
HALF_INCH = 720  # Word counts in 1/20 of a point

HIGHLIGHTS = {"yellow": "#FFFF00", "green": "#00FF00", "cyan": "#00FFFF", "magenta": "#FF00FF", "blue": "#0000FF",
              "red": "#FF0000", "darkBlue": "#000080", "darkCyan": "#008080", "darkGreen": "#008000",
              "darkMagenta": "#800080", "darkRed": "#800000", "darkYellow": "#808000", "lightGray": "#C0C0C0"}


class NotWord(ValueError):
    pass


def font_name(name: str | None) -> str | None:
    """The nearest font the app has; None = the app's normal font."""
    n = (name or "").lower()
    for ours, pattern in (
        ("Georgia", "georgia"), ("Cambria", "cambria"), ("Courier New", "courier|consolas|mono|console"),
        ("Calibri", "calibri|aptos|candara|segoe|corbel|trebuchet|carlito"),
        ("Arial", "arial|helvetica|verdana|tahoma|lucida sans|liberation sans"),
        ("Times New Roman", "times|garamond|palatino|antiqua|century|baskerville|computer modern|liberation serif"),
    ):
        if re.search(pattern, n):
            return ours
    return None


def color(value: str | None) -> str | None:
    """A text colour worth keeping: not black, white or grey (those must follow the light/dark mode)."""
    if not value or not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
        return None
    rgb = [int(value[i:i + 2], 16) for i in (0, 2, 4)]
    return f"#{value.upper()}" if max(rgb) - min(rgb) > 40 else None


def _parse(archive: zipfile.ZipFile, name: str):
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_PART:
        raise NotWord("This Word file is too big")
    data = archive.read(info)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:  # Word never writes these; they can be used for attacks
        raise NotWord("This is not a normal Word file")
    return ElementTree.fromstring(data)


def _on(e) -> bool:
    return e.get(W + "val", "true") not in ("0", "false", "none", "off")


def _number(text: str | None) -> float:
    try:
        return float(text or 0)
    except ValueError:
        return 0.0


class _Doc:
    def __init__(self, archive: zipfile.ZipFile):
        self.body = None
        document = _parse(archive, "word/document.xml")
        if document is not None:
            self.body = document.find(W + "body")
        if self.body is None:
            raise NotWord("This is not a Word (.docx) file")
        self.theme = self._theme(_parse(archive, "word/theme/theme1.xml"))
        self.links = {}
        rels = _parse(archive, "word/_rels/document.xml.rels")
        for rel in rels if rels is not None else ():
            if rel.get("Type", "").endswith("/hyperlink"):
                self.links[rel.get("Id")] = rel.get("Target", "")
        self.styles, self.default_style = {}, None
        self.default_text, self.default_line = {}, {}
        self._read_styles(_parse(archive, "word/styles.xml"))
        self.numbers = self._numbering(_parse(archive, "word/numbering.xml"))

    @staticmethod
    def _theme(root) -> dict:
        found = {}
        for kind in ("major", "minor"):
            latin = root.find(f".//{A}{kind}Font/{A}latin") if root is not None else None
            if latin is not None:
                found[kind] = latin.get("typeface")
        return found

    def _read_styles(self, root) -> None:
        if root is None:
            return
        for tag, target in (("rPr", self.default_text), ("pPr", self.default_line)):
            e = root.find(f"{W}docDefaults/{W}{tag}Default/{W}{tag}")
            if e is not None:
                target.update(self.text(e) if tag == "rPr" else self.line(e))
        for s in root.findall(W + "style"):
            based = s.find(W + "basedOn")
            rpr, ppr = s.find(W + "rPr"), s.find(W + "pPr")
            self.styles[s.get(W + "styleId")] = (
                based.get(W + "val") if based is not None else None,
                self.text(rpr) if rpr is not None else {}, self.line(ppr) if ppr is not None else {})
            if s.get(W + "type") == "paragraph" and s.get(W + "default") in ("1", "true"):
                self.default_style = s.get(W + "styleId")

    def style(self, style_id: str | None) -> tuple[dict, dict]:
        """(text, line) settings of a style, with the ones it is based on underneath."""
        chain, seen = [], set()
        while style_id in self.styles and style_id not in seen:
            seen.add(style_id)
            based, text, line = self.styles[style_id]
            chain.append((text, line))
            style_id = based
        texts, lines = {}, {}
        for text, line in reversed(chain):
            texts.update(text)
            lines.update(line)
        return texts, lines

    def _numbering(self, root) -> dict:
        """(list id, level) -> (kind, that level's own indents)"""
        if root is None:
            return {}
        kinds = {}
        for a in root.findall(W + "abstractNum"):
            for lvl in a.findall(W + "lvl"):
                fmt, ppr = lvl.find(W + "numFmt"), lvl.find(W + "pPr")
                fmt = fmt.get(W + "val") if fmt is not None else "decimal"
                kind = None if fmt == "none" else "bullet" if fmt == "bullet" else "ordered"
                kinds[a.get(W + "abstractNumId"), lvl.get(W + "ilvl")] = (kind, self.line(ppr) if ppr is not None else {})
        out = {}
        for n in root.findall(W + "num"):
            ref = n.find(W + "abstractNumId")
            for (abstract, level), value in kinds.items():
                if ref is not None and ref.get(W + "val") == abstract:
                    out[n.get(W + "numId"), level] = value
        return out

    # ---------- settings written in one place ----------
    def text(self, rpr) -> dict:
        s = {}
        for e in rpr:
            tag, val = e.tag.removeprefix(W), e.get(W + "val")
            if tag in ("b", "i", "strike"):
                s[{"b": "bold", "i": "italic"}.get(tag, tag)] = _on(e)
            elif tag == "u":
                s["underline"] = val not in (None, "none")
            elif tag == "sz":
                s["size"] = _number(val) / 2
            elif tag == "rFonts":
                theme = e.get(W + "asciiTheme") or e.get(W + "hAnsiTheme")
                name = self.theme.get(theme[:5]) if theme else e.get(W + "ascii") or e.get(W + "hAnsi")
                if name:
                    s["font"] = name
            elif tag == "color":
                s["color"] = val
            elif tag == "highlight":
                s["background"] = HIGHLIGHTS.get(val or "")
            elif tag == "vertAlign":
                s["script"] = {"superscript": "super", "subscript": "sub"}.get(val or "")
            elif tag == "vanish":
                s["hidden"] = _on(e)
        return s

    @staticmethod
    def line(ppr) -> dict:
        s = {}
        for e in ppr:
            tag, val = e.tag.removeprefix(W), e.get(W + "val")
            if tag == "jc":
                s["align"] = {"center": "center", "right": "right", "end": "right", "both": "justify",
                              "distribute": "justify"}.get(val or "")
            elif tag == "spacing" and e.get(W + "line"):
                s["spacing"] = (_number(e.get(W + "line")), e.get(W + "lineRule", "auto"))
            elif tag == "ind":
                left = e.get(W + "left") or e.get(W + "start")
                if left is not None:
                    s["left"] = _number(left)
                if e.get(W + "hanging") is not None:
                    s["first"] = -_number(e.get(W + "hanging"))
                elif e.get(W + "firstLine") is not None:
                    s["first"] = _number(e.get(W + "firstLine"))
            elif tag == "numPr":
                num, level = e.find(W + "numId"), e.find(W + "ilvl")
                if num is not None:
                    s["num"] = num.get(W + "val")
                if level is not None:
                    s["level"] = level.get(W + "val")
        return s

    # ---------- the text ----------
    def pieces(self) -> list[dict]:
        out = []
        for block in self._blocks(self.body):
            if block.tag == W + "p":
                self._paragraph(block, out)
            else:
                for row in block.iter(W + "tr"):
                    for i, cell in enumerate(row.findall(W + "tc")):
                        if i:
                            out.append({"insert": "   "})
                        for j, p in enumerate(cell.iter(W + "p")):
                            if j:
                                out.append({"insert": " "})
                            self._runs(p, self._base(p)[0], out)
                    out.append({"insert": "\n"})
        while out and out[-1]["insert"] == "\n" and (len(out) == 1 or out[-2]["insert"].endswith("\n")):
            out.pop()  # no empty lines at the end
        return out

    def _blocks(self, parent):
        for e in parent:
            if e.tag in (W + "p", W + "tbl"):
                yield e
            elif e.tag in (W + "sdt", W + "sdtContent", W + "ins", W + "customXml"):
                yield from self._blocks(e)

    def _base(self, p) -> tuple[dict, dict]:
        """How the paragraph's letters and lines look before anything set on single words."""
        ppr = p.find(W + "pPr")
        ref = ppr.find(W + "pStyle") if ppr is not None else None
        text, line = self.style(ref.get(W + "val") if ref is not None else self.default_style)
        own = self.line(ppr) if ppr is not None else {}
        merged = {**self.default_line, **line, **own}
        kind, list_line = self.numbers.get((merged.get("num"), merged.get("level", "0")), (None, {}))
        # the list's indents win over the style's, but not over those set by hand
        return {**self.default_text, **text}, {**self.default_line, **line, **list_line, **own, "list": kind}

    def _paragraph(self, p, out: list) -> None:
        text, line = self._base(p)
        start = len(out)
        tabbed = self._runs(p, text, out)
        size = next((x["attributes"].get("size", 12) for x in out[start:] if "attributes" in x), text.get("size", 12))
        s = {}
        if line.get("align"):
            s["align"] = line["align"]
        amount, rule = line.get("spacing", (240, "auto"))
        ratio = amount / 240 if rule == "auto" else amount / 20 / (size * 1.15)
        if ratio >= 1.05:
            s["line-height"] = round(min(ratio, 4), 2)
        if line["list"]:
            s["list"] = line["list"]
            level = int(_number(line.get("level", "0")))
            if level > 0:
                s["indent"] = min(level, 8)
        else:
            left, first = line.get("left", 0), line.get("first", 0)
            if first <= -180:
                s["hanging"] = True
                left += first
            elif first >= 180 or tabbed:
                s["first-line"] = True
            steps = min(8, max(0, round(left / HALF_INCH)))
            if steps:
                s["indent"] = steps
        # a line break inside a paragraph ends a line there too
        for x in out[start:]:
            if x["insert"] == "\n":
                x["attributes"] = s
        out.append({"insert": "\n", "attributes": s})

    def _runs(self, parent, base: dict, out: list, link: str | None = None) -> bool:
        """Adds the paragraph's words; True when it began with the Tab key (an indent made by hand)."""
        start, tabbed = len(out), False
        for e in parent:
            if e.tag == W + "hyperlink":
                target = self.links.get(e.get(R + "id"))
                tabbed |= self._runs(e, base, out, target or link)
            elif e.tag in (W + "ins", W + "smartTag", W + "sdt", W + "sdtContent"):
                tabbed |= self._runs(e, base, out, link)
            elif e.tag == W + "r":
                rpr = e.find(W + "rPr")
                look = dict(base)
                if rpr is not None:
                    ref = rpr.find(W + "rStyle")
                    if ref is not None:
                        look.update(self.style(ref.get(W + "val"))[0])
                    look.update(self.text(rpr))
                if look.get("hidden"):
                    continue
                words = ""
                for c in e:
                    if c.tag == W + "t":
                        words += c.text or ""
                    elif c.tag == W + "tab":
                        if len(out) == start and not words:
                            tabbed = True
                        else:
                            words += "\u2003"
                    elif c.tag == W + "noBreakHyphen":
                        words += "-"
                    elif c.tag == W + "br" and c.get(W + "type", "textWrapping") == "textWrapping":
                        self._add(words, look, link, out)
                        out.append({"insert": "\n"})
                        words = ""
                self._add(words, look, link, out)
        return tabbed

    @staticmethod
    def _add(words: str, look: dict, link: str | None, out: list) -> None:
        if not words:
            return
        s = {k: True for k in ("bold", "italic", "strike") if look.get(k)}
        if look.get("underline") and not link:
            s["underline"] = True
        size = min(96, max(6, look.get("size", 10)))  # Word's own default is 10
        if size != 12:
            s["size"] = int(size) if size == int(size) else size
        if font := font_name(look.get("font")):
            s["font"] = font
        if link:
            s["link"] = link
        elif shade := color(look.get("color")):
            s["color"] = shade
        for k in ("background", "script"):
            if look.get(k):
                s[k] = look[k]
        out.append({"insert": words, "attributes": s} if s else {"insert": words})


def read_docx(data: bytes) -> list[dict]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return _Doc(archive).pieces()
    except (zipfile.BadZipFile, ElementTree.ParseError, RuntimeError, NotImplementedError, RecursionError) as e:
        raise NotWord("This is not a Word (.docx) file, or it has a password") from e
