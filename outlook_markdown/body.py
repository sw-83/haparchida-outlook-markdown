# SPDX-License-Identifier: MIT
"""Mail bodies as readable text: HTML and RTF to plain Markdown-style text, hidden text kept apart.

Text a reader cannot see (display:none, font size 0 ...) can carry instructions aimed at AI tools, so it is
never mixed into the result; it is returned separately.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
DROP = {"script", "style", "head", "title", "template", "svg", "math", "object"}
IN_HEAD = DROP | {"meta", "link", "base", "noscript"}
BLOCK = {"p", "div", "section", "article", "header", "footer", "main", "center", "address", "form", "fieldset", "dl", "dt",
         "dd", "h1", "h2", "h3", "h4", "h5", "h6", "table", "caption", "figure", "figcaption", "tr", "td", "th", "tbody",
         "thead", "tfoot", "body", "html", "pre", "ul", "ol", "li", "blockquote", "hr"}
PARAGRAPH = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "pre", "ul", "ol"}
# a start tag ends these open elements, unless one of the limits lies between (as browsers do)
ENDS_P = (BLOCK | {"hr"}) - {"tr", "td", "th", "tbody", "thead", "tfoot", "caption", "body", "html", "dd", "dt", "li"}
IMPLIED = {**{t: ({"p"}, {"td", "th", "table"}) for t in ENDS_P}, "li": ({"li"}, {"ul", "ol", "table"}),
           "td": ({"td", "th"}, {"table"}), "th": ({"td", "th"}, {"table"}),
           **{t: ({"tr", "td", "th"}, {"table"}) for t in ("tr", "tbody", "thead", "tfoot")}}
MAX_DEPTH = 50                          # nesting of quotes, lists and tables; deeper levels are kept as text
MAX_CSS = 500_000
STRUCK = {"s", "strike", "del"}
_COLOUR = re.compile(r"#[0-9a-f]{3,8}\b|(?:rgb|hsl)a?\([^()]*\)|[a-z]+")
_PICTURE = re.compile(r"url\(|gradient\(")
NO_COLOUR = {"none", "transparent", "inherit", "initial", "unset", "repeat", "no", "x", "y", "scroll", "fixed", "local", "left", "right", "top", "bottom", "center",
             "auto", "cover", "contain", "px", "pt", "em", "rem"}
NEAR_WHITE = 250                        # of 255: nobody can read #fefefe on white
HTML_START = re.compile(r"^\s*(?:<\?xml[^>]*>\s*)?(?:<!--.*?-->\s*)*<(?:!doctype\s+html|html|head|body|meta|div|p|table|span|font|style)\b[^>]*>",
                        re.I | re.S)


class _Cell:
    def __init__(self):
        self.out, self.complex = [], False


class _Table:
    def __init__(self):
        self.rows, self.cell = [], None


def _declarations(style: str) -> dict:
    """CSS declarations by property, lower case; the last one wins."""
    out = {}
    for part in style.lower().split(";"):
        name, colon, value = part.partition(":")
        if colon:
            out[name.strip()] = value.replace("!important", "").strip()
    return out


_COMPOUND = re.compile(r"([a-zA-Z][\w-]*|\*)?((?:[.#][\w-]+)*)")
_HIDES = {"display", "visibility", "font", "font-size", "opacity", "mso-hide", "color", "text-indent", "position", "left", "top", "right", "bottom", "margin-left",
          "margin-top", "margin-right", "margin-bottom", "overflow", "height", "max-height"}
MAX_RULES = 2000


def _compound(text: str):
    """(tag, id, classes) of 'p', '#h' or 'div.x', or None for anything else."""
    m = _COMPOUND.fullmatch(text)
    if not m or not text:
        return None
    names = re.findall(r"[.#][\w-]+", m.group(2))
    return (m.group(1) or "*").lower(), next((n[1:] for n in names if n[0] == "#"), ""), frozenset(n[1:] for n in names if n[0] == ".")


def _css_rules(css: str) -> list:
    """[(weight, parts, declarations)] of the rules _css_classes does not read: '#h', 'h6', 'div p.h', '.a > .h'. Only what can hide text."""
    out, depth, selector, blocked = [], 0, "", 0
    css = "".join([p if n == 0 else p.partition("*/")[2] for n, p in enumerate(css[:MAX_CSS].split("/*"))]).replace("<!--", " ").replace("-->", " ")
    for token in re.split(r"([{}])", css):
        if token == "{":
            depth += 1
            blocked = 1 if depth == 1 and "@" in selector else blocked
        elif token == "}":
            depth = max(0, depth - 1)
            blocked = blocked if depth else 0
        elif depth == 0:
            selector = token
        elif depth == 1 and not blocked:
            style = ";".join(f"{k}:{v}" for k, v in _declarations(token).items() if k in _HIDES)
            for one in selector.split(",") if style else ():
                if len(out) >= MAX_RULES or re.fullmatch(r"\s*[a-zA-Z0-9]*\.[\w-]+\s*", one):
                    continue
                words = re.findall(r">|[^\s>]+", one)
                parts = [w if w == ">" else _compound(w) for w in words]
                if parts and None not in parts and ">" not in (parts[0], parts[-1]):
                    real = [p for p in parts if p != ">"]
                    out.append(((sum(bool(p[1]) for p in real), sum(len(p[2]) for p in real), sum(p[0] != "*" for p in real)), parts, style))
    return out


def _fits(part: tuple, element: tuple) -> bool:
    return part[0] in ("*", element[0]) and part[1] in ("", element[1]) and part[2] <= element[2]


def _applies(parts: list, element: tuple, stack: list) -> bool:
    """Does a rule apply to an element, given the open elements around it?"""
    if not _fits(parts[-1], element):
        return False
    n, at, direct = len(parts) - 2, len(stack) - 1, False
    while n >= 0:
        if parts[n] == ">":
            direct, n = True, n - 1
            continue
        while at >= 0 and not _fits(parts[n], stack[at][3]):
            if direct:
                return False
            at -= 1
        if at < 0:
            return False
        n, at, direct = n - 1, at - 1, False
    return True


def _css_classes(css: str) -> dict:
    """Declarations of simple rules such as '.x' or 'div.x'. Rules inside @media and combined selectors are left out; the key ''
    says that one of those sets a background."""
    css = "".join([p if n == 0 else p.partition("*/")[2] for n, p in enumerate(css[:MAX_CSS].split("/*"))])
    css = css.replace("<!--", " ").replace("-->", " ")
    out, depth, selector, blocked = {}, 0, "", 0
    for token in re.split(r"([{}])", css):
        if token == "{":
            depth += 1
            if depth == 1 and "@" in selector:
                blocked = 1
        elif token == "}":
            depth = max(0, depth - 1)
            blocked = blocked if depth else 0
        elif depth == 0:
            selector = token
        elif depth == 1 and not blocked:
            for one in selector.split(","):
                m = re.fullmatch(r"\s*[a-zA-Z0-9]*\.([\w-]+)\s*", one)
                if m:
                    out[m.group(1)] = f"{out.get(m.group(1), '')};{token}"
                elif _ground(next(iter([v for k, v in _declarations(token).items() if k in ("background", "background-color", "background-image")]), "")):
                    out[""] = "dark"
    return out


def _white(colour: str) -> bool:
    """White, or so close to it that text in this colour cannot be read on white paper."""
    colour = colour.strip()
    if colour in ("white", "window"):
        return True
    m = re.fullmatch(r"#([0-9a-f]{3,8})", colour)
    if m:
        digits = m.group(1)
        values = [int(c * 2, 16) for c in digits[:3]] if len(digits) < 6 else [int(digits[i:i + 2], 16) for i in (0, 2, 4)]
        return min(values) >= NEAR_WHITE
    m = re.fullmatch(r"rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\b[^()]*\)", colour)
    return bool(m) and min(map(int, m.groups())) >= NEAR_WHITE


def _ground(back: str):
    """True for a background that shows white text, False for a white one, None if nothing is said ('transparent', 'none repeat')."""
    if _PICTURE.search(back):
        return True
    colours = [c for c in _COLOUR.findall(back) if c not in NO_COLOUR]
    return not _white(colours[-1]) if colours else None


def _outside(css: dict) -> bool:
    """Text moved out of the window: left:-9999px, text-indent:-9999px. A box centred with left:50%;margin-left:-300px is not."""
    names = ["text-indent", "margin-left", "margin-top"] + (["left", "top", "right", "bottom"] if css.get("position") in ("absolute", "fixed", "relative") else [])
    names = [n for n in names if not (n.startswith("margin-") and re.match(r"0*[1-9]", css.get(n[7:], "")))]
    return any(re.match(r"-(?:(?:[3-9]\d\d|\d{4,})(?:\.\d+)?(?:px|pt)?|\d{2,}(?:\.\d+)?(?:em|rem|cm|in|vw)|\d{3,}(?:\.\d+)?%)$", css.get(n, "")) for n in names)


def _size(css: dict):
    """'none' for a font size nobody can read, 'shown' for a size of its own, '' if nothing is said."""
    value = css.get("font-size", "")
    if not value and "font" in css:
        m = re.search(r"(?:^|\s)(\d*\.?\d+(?:p[xtc]|r?em|ex|%|[cm]m|in|v[wh])|0)(?:\s*/|\s|$)", css["font"])
        value = m.group(1) if m else ""
    m = re.match(r"(\d*\.?\d+)\s*(%|[a-z]*)", value)
    if not m:
        return "shown" if re.match(r"(?:xx?-)?(?:small|large)|medium", value) else ""
    number, unit = float(m.group(1)), m.group(2)
    if number <= {"px": 1, "pt": 1, "%": 10, "em": 0.1, "rem": 0.1, "ex": 0.2}.get(unit, 0):
        return "none"
    return "shown" if unit not in ("em", "%", "ex", "") else ""        # rem does not depend on the element around it


class _Html(HTMLParser):
    """Builds text with marks that _finish turns into layout: \\x00 paragraph, \\x04 new block, \\x01 list item,
    \\x05 list indent, \\x02 and \\x03 quote start and end. A real line break is \\n.

    Two kinds of hiding: `hide` counts elements that are not shown at all (display:none); `look` holds what a child
    can undo: size, visibility, white text on a white ground. Only text is affected by `look`, not the layout."""

    def __init__(self, white_is_hidden=True):
        super().__init__(convert_charrefs=True)
        self.out, self.hidden, self.css, self.classes, self.rules, self.rule_count = [], [], [], {}, {}, 0
        self.white_is_hidden, self.white_words = white_is_hidden, 0
        self.stack = []                 # (tag, what it switched on, look before)
        self.look = (False, False, False, False, False)     # too small, invisible, white, on a coloured ground, struck out
        self.open = Counter()           # open tags, so that stray end tags stay cheap
        self.drop = self.hide = self.pre = self.quote = 0
        self.lists, self.tables, self.links = [], [], []

    @property
    def unseen(self):
        small, invisible, white, ground, _struck = self.look
        return small or invisible or (white and not ground and self.white_is_hidden and "" not in self.classes)      # a background nobody read

    @staticmethod
    def _element(tag, a):
        return tag, a.get("id", "").strip(), frozenset(a.get("class", "").split()[:20])

    def _look(self, tag, a):
        """(not shown at all, new look) of an element."""
        style = a.get("style", "")
        element = self._element(tag, a)
        near = [element[0], "*", "#" + element[1], *("." + c for c in element[2])] if self.rules else ()
        light = [(w, s) for w, _n, parts, s in sorted((r for k in near for r in self.rules.get(k, ())), key=lambda r: r[:2]) if _applies(parts, element, self.stack)]
        style = ";".join([s for w, s in light if w > (0, 1, 1)] + [style])
        for name in a.get("class", "").split()[:20]:
            if name in self.classes:
                style = f"{self.classes[name]};{style}"
        style = ";".join([s for w, s in light if w <= (0, 1, 1)] + [style])      # a class weighs more than a tag, an ID more than a class
        css = _declarations(style) if style else {}
        small, invisible, white, ground, struck = self.look
        size = _size(css) or ("shown" if tag == "font" and a.get("size") else "")
        small = size == "none" if size else small
        if css.get("visibility"):
            invisible = css["visibility"] != "visible"
        colour = css.get("color") or a.get("color", "").strip().lower()
        if colour:
            white = _white(colour)
            invisible = invisible or colour == "transparent"
        back = css.get("background-color") or css.get("background") or a.get("bgcolor", "").strip().lower() or (
            "url(" if a.get("background") or css.get("background-image", "none") != "none" else "")
        shows = _ground(back) if back else None
        ground = ground if shows is None else shows
        struck = struck or tag in STRUCK or "line-through" in css.get("text-decoration", "") + css.get("text-decoration-line", "")
        gone = ("hidden" in a or css.get("display") == "none" or css.get("mso-hide") == "all" or _outside(css)
                or bool(re.match(r"0(?:\.0+)?$", css.get("opacity", "")))
                or (css.get("overflow") == "hidden" and any(re.match(r"0(?:px|pt)?$", css.get(k, "")) for k in ("height", "max-height"))))
        return gone, (small, invisible, white, ground, struck)

    # output goes to the current table cell, or to the text
    @property
    def sink(self):
        for t in reversed(self.tables):
            if t.cell is not None:
                return t.cell.out
        return self.out

    def newline(self, paragraph=False):
        self.sink.append("\x00" if paragraph else "\x04")

    def _imply_end(self, tag):
        """Ends what this start tag ends without an end tag: 'p' before a new block, 'td' before the next cell ..."""
        if tag not in IN_HEAD and (self.open["head"] or self.open["title"]):
            self.handle_endtag("head" if self.open["head"] else "title")
        targets, limits = IMPLIED.get(tag, ((), ()))
        if not any(self.open[t] for t in targets):
            return
        last = ""
        for n in range(len(self.stack) - 1, max(-1, len(self.stack) - 201), -1):
            name = self.stack[n][0]
            if name in limits:
                break
            if name in targets:
                last = name
        if last:
            self.handle_endtag(last)

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        self._imply_end(tag)
        gone, look = self._look(tag, a)
        if tag in VOID:
            if self.drop or self.hide or gone:
                return
            if tag == "br":
                self.sink.append("\n")
            elif tag == "hr":
                self.newline(True)
            elif tag == "img" and a.get("alt", "").strip() and not re.search(r"\.(png|jpe?g|gif|bmp)\b", a["alt"], re.I):
                self.handle_data(f"[image: {' '.join(a['alt'].split())}]")
            return
        state = ""
        if tag in DROP:
            self.drop += 1
            state = "drop"
        elif gone:
            self.hide += 1
            state = "hide"
        elif tag == "table" and len(self.tables) >= MAX_DEPTH:
            state = "flat"
        self.stack.append((tag, state, self.look, self._element(tag, a)))
        self.look = look
        self.open[tag] += 1
        if self.drop or self.hide:
            return
        if state == "flat":
            self.newline(True)
            return
        if tag == "table":
            self.newline(True)
            if self.tables and self.tables[-1].cell is not None:
                self.tables[-1].cell.complex = True
            self.tables.append(_Table())
            return
        if tag == "tr" and self.tables:
            self._end_cell()
            self.tables[-1].rows.append([])
            return
        if tag in ("td", "th") and self.tables:
            self._end_cell()
            if not self.tables[-1].rows:
                self.tables[-1].rows.append([])
            self.tables[-1].cell = _Cell()
            return
        if tag in BLOCK:
            self.newline(tag in PARAGRAPH and not (tag in ("ul", "ol") and self.lists))
        if tag == "pre":
            self.pre += 1
        elif tag in ("ul", "ol"):
            self.lists.append([tag, 0])
        elif tag == "li":
            kind = self.lists[-1] if self.lists else ["ul", 0]
            kind[1] += 1
            if not self.unseen:
                self.sink.append("\x05" * min(MAX_DEPTH, max(0, len(self.lists) - 1)) + ("- " if kind[0] == "ul" else f"{kind[1]}. ") + "\x01")
        elif tag == "blockquote":
            self.sink.append("\x02")
        elif tag == "a":
            self.links.clear()          # a link cannot hold another one
            self.links.append((a.get("href", "").strip(), self.sink, len(self.sink)))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID or not self.open[tag]:
            return
        while self.stack:
            t, state, self.look, _element = self.stack.pop()
            self.open[t] -= 1
            if state == "drop":
                self.drop -= 1
                if t == "style" and self.css:
                    for name, rule in _css_classes("".join(self.css)).items():
                        self.classes[name] = f"{self.classes.get(name, '')};{rule}"
                    for weight, parts, rule in _css_rules("".join(self.css)):
                        tag_, id_, classes = parts[-1]          # kept under what the element itself must have, so that long style sheets stay fast
                        key = "#" + id_ if id_ else "." + min(classes) if classes else tag_
                        self.rule_count += 1
                        if self.rule_count <= MAX_RULES:
                            self.rules.setdefault(key, []).append((weight, self.rule_count, parts, rule))
                    self.css.clear()
            elif state == "flat":
                self.newline(True)
            elif state == "hide":
                self.hide -= 1
                self.hidden.append("\n")
            elif not (self.drop or self.hide):
                self._close(t)
            if t == tag:
                break

    def _close(self, tag):
        if tag == "table":
            self._end_table()
        elif tag in ("td", "th"):
            self._end_cell()
        elif tag == "a" and self.links:
            href, sink, start = self.links.pop()
            label = " ".join(re.sub(r"[\x00\x04]", " ", "".join(sink[start:])).split())
            plain = re.sub(r"^https?://|/$", "", href)
            if re.match(r"https?://", href, re.I) and label and plain != re.sub(r"^https?://|/$", "", label):
                sink[start:] = [f"[{label}]({href})"]
        elif tag == "blockquote":
            self.sink.append("\x03")
            self.newline()
        elif tag in ("ul", "ol"):
            if self.lists:
                self.lists.pop()
            self.newline(not self.lists)
        elif tag in BLOCK and tag != "tr":
            self.newline(tag in PARAGRAPH)
        if tag == "pre":
            self.pre = max(0, self.pre - 1)

    def _end_cell(self):
        t = self.tables[-1] if self.tables else None
        if t is not None and t.cell is not None:
            t.rows[-1].append((_finish(t.cell.out), t.cell.complex))
            t.cell = None

    def _end_table(self):
        if not self.tables:
            return
        self._end_cell()
        rows = [r for r in self.tables.pop().rows if any(text for text, _ in r)]
        cells = [c for r in rows for c in r]
        is_data = len(rows) >= 2 and max(map(len, rows)) >= 2 and not any(
            cx or len(text) > 300 or text.count("\n") > 3 for text, cx in cells)
        if is_data:
            width = max(map(len, rows))
            lines = ["| " + " | ".join([re.sub(r"\s+", " ", text).replace("|", "\\|") for text, _ in r] + [""] * (width - len(r))) + " |"
                     for r in rows]
            lines.insert(1, "| " + " | ".join(["---"] * width) + " |")
            text = "\n".join(lines)
        else:
            text = "\x00".join(text for text, _ in cells if text)
        self.newline(True)
        self.sink.append(text)
        self.newline(True)

    def handle_data(self, data):
        if self.drop:
            if self.stack and self.stack[-1][0] == "style":
                self.css.append(data)
            return
        if self.hide or (self.unseen and data.strip()):
            if not self.hide and not (self.look[0] or self.look[1]):
                self.white_words += len(re.findall(r"\w+", data))
            self.hidden.append(data if self.hide else data + " ")
            return
        if self.pre:
            data = data.replace("\r\n", "\n")
            self.sink.append(f"\x06{data}\x07" if self.look[4] and data.strip() else data)
            return
        if self.tables and self.tables[-1].cell is None and not data.strip():
            return                                          # white space between rows and cells
        data = re.sub(r"[ \t\r\n\f]+", " ", data)
        self.sink.append(f"\x06{data}\x07" if self.look[4] and data.strip() else data)

    def finish(self):
        while self.tables:
            self._end_table()


def _strike(text: str) -> str:
    """Struck-out words as ~~words~~, so that nobody reads them as valid."""
    def mark(m):
        words = m.group(1).strip(" \n")
        start = m.group(1).find(words) if words else 0
        return f"{m.group(1)[:start]}~~{words}~~{m.group(1)[start + len(words):]}" if words else m.group(1)
    return re.sub(r"\x06([^\x06\x07]*)\x07", mark, re.sub(r"\x07([ ]*)\x06", r"\1", text))


def _finish(parts) -> str:
    """Paragraph marks, list marks and quote marks to text."""
    text = _strike("".join(parts))
    text = re.sub(r"\x01[ \n\x00\x04]*", "", text)

    def gap(m):
        run = m.group(0)
        if "\x00" not in run and "\x04" not in run:
            return run
        if "\x00" in run:
            return "\n\n"
        return "\n\n" if "\n" in run.partition("\x04")[2] else "\n"      # <br> alone in a block is an empty line
    text = re.sub(r"[ \n\x00\x04]+", gap, text).replace("\x05", "  ")
    out, depth = [], 0

    def quoted(words):
        return "> " * min(depth, MAX_DEPTH) + words
    for line in text.split("\n"):
        pieces = re.split(r"([\x02\x03])", line)
        buf = ""
        for p in pieces:
            if p == "\x02":
                if buf.strip():
                    out.append(quoted(buf.strip()))
                buf, depth = "", depth + 1
            elif p == "\x03":
                if buf.strip():
                    out.append(quoted(buf.strip()))
                buf, depth = "", max(0, depth - 1)
            else:
                buf += p
        if len(pieces) == 1 or buf.strip():
            out.append(quoted(buf.rstrip()).rstrip() if depth else buf.rstrip())
    lines = [re.sub(r"^ (?! )", "", l) for l in out]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n ")


def _tidy(html: str) -> str:
    """Markup that trips Python's parser or makes it slow: Office's bare conditional marks, and tags and comments
    that never end. Everything here runs in linear time."""
    html = (html or "").translate(dict.fromkeys(range(8)))
    # a mark that also ends a comment ("<![endif]-->") must stay
    html = re.sub(r"<!\[[^<>]*(?<!--)>", "", html).replace("<![", "<!")
    if re.search(r"<title\b", html, re.I) and not re.search(r"</title\b", html, re.I):
        html = re.sub(r"<title\b[^<>]*>", "", html, flags=re.I)       # it would swallow the whole mail
    end = html.rfind("-->") + 3 if "-->" in html else 0
    html = html[:end] + html[end:].replace("<!--", "<!")
    end = html.rfind(">") + 1
    return html[:end] + html[end:].replace("<", "&lt;")


def _convert(html: str, white_is_hidden: bool) -> _Html:
    p = _Html(white_is_hidden)
    p.feed(html)
    p.close()
    p.finish()
    return p


def html_to_text(html: str) -> tuple:
    """(visible text, hidden text)."""
    html = _tidy(html)
    p = _convert(html, True)
    text = _finish(p.out)
    if p.white_words and not _words(text):                  # nothing else to read: a dark design, not a trick
        p = _convert(html, False)
        text = _finish(p.out)
    hidden = re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad\u034f\u2007]", "", "".join(p.hidden))
    return text.replace("\u00a0", " "), " ".join(hidden.split())


# ── RTF ───────────────────────────────────────────────────────────────────────

SKIP_DEST = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer", "headerl", "headerr", "footerl",
             "footerr", "listtable", "listoverridetable", "rsidtbl", "generator", "themedata", "datastore", "xmlnstbl", "fldinst"}
CHARSET = {0: 1252, 128: 932, 129: 949, 134: 936, 136: 950, 161: 1253, 162: 1254, 163: 1258, 177: 1255, 178: 1256, 186: 1257,
           204: 1251, 222: 874, 238: 1250}
SYMBOL = {"par": "\n", "line": "\n", "sect": "\n", "page": "\n", "row": "\n", "tab": "\t", "cell": "\t", "emdash": "\u2014",
          "endash": "\u2013", "lquote": "\u2018", "rquote": "\u2019", "ldblquote": "\u201c", "rdblquote": "\u201d", "bullet": "\u2022",
          "emspace": " ", "enspace": " ", "qmspace": " "}
_RTF = re.compile(rb"\\([a-zA-Z]{1,32})(-?\d{1,10})?[ ]?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|([\r\n]+)|([^\\{}\r\n]+)|(.)", re.S)


def codec(codepage) -> str:
    special = {65001: "utf-8", 20127: "ascii", 28591: "cp1252", 28605: "iso8859-15", 20866: "koi8-r", 21866: "koi8-u", 936: "gb18030",
               54936: "gb18030", 51949: "cp949", 50220: "iso2022-jp", 50221: "iso2022-jp", 51932: "euc-jp", 50225: "iso2022-kr"}
    name = special.get(codepage) or (f"iso8859-{codepage - 28590}" if 28592 <= (codepage or 0) <= 28606 else f"cp{codepage}")
    try:
        b"".decode(name)
        return name
    except LookupError:
        return "cp1252"


def _rtf_stream(raw: bytes) -> tuple:
    """(text, hidden text, is HTML). With HTML inside the RTF, its tags are put back and the RTF-only parts left out."""
    is_html = b"\\fromhtml1" in raw[:4096]
    out, unseen, buf = [], [], bytearray()
    ansi, fonts, font_def = 1252, {}, None
    # state per group: skip, in an htmltag, htmlrtf (RTF-only part), uc, font code page, hidden (\\v), struck out
    state, stack, pending = [False, False, False, 1, None, False, False], [], 0

    def emit(text):
        struck = state[6] and not is_html and text.strip()
        (unseen if state[5] and not is_html else out).append(f"\x06{text}\x07" if struck else text)

    def flush():
        if buf:
            emit(bytes(buf).decode(codec(state[4] or ansi), "replace"))
            buf.clear()

    def visible():
        return not state[0] and not (is_html and state[2] and not state[1])

    pos, star = 0, False
    while pos < len(raw):
        m = _RTF.match(raw, pos)
        pos = m.end()
        word, num, hexa, sym, brace, _nl, text, _other = m.groups()
        if brace == b"{":
            flush()
            stack.append(list(state))
            pending = 0
            star = False
            continue
        if brace == b"}":
            flush()
            if stack:
                state = stack.pop()
            pending = 0
            continue
        if word is not None:
            w, n = word.decode("ascii"), int(num) if num else None
            if w == "bin":
                pos += max(0, min(n or 0, len(raw)))
                continue
            if star:
                star = False
                if w == "htmltag" and is_html:
                    flush()
                    state[1] = True
                else:
                    state[0] = True
                continue
            if w == "u" and n is not None:
                flush()
                if visible() and -32768 <= n <= 65535:
                    emit(chr(n & 0xFFFF))
                pending = state[3]
                continue
            if w == "uc":
                state[3] = max(0, n or 0)
            elif w == "ansicpg" and n:
                ansi = n
            elif w == "fonttbl":
                state[0] = True
                font_def = -1
            elif w == "f" and n is not None:
                if state[0] and font_def is not None:
                    font_def = n
                else:
                    flush()
                    state[4] = fonts.get(n)
            elif w == "fcharset" and state[0] and font_def is not None:
                if n in CHARSET and n != 0:
                    fonts[font_def] = CHARSET[n]
            elif w in ("v", "webhidden", "plain"):
                flush()
                state[5] = w != "plain" and n != 0
                state[6] = state[6] and w != "plain"
                unseen.append(" ")
            elif w in ("strike", "striked"):
                flush()
                state[6] = n != 0
            elif w == "htmlrtf":
                flush()
                state[2] = n != 0
            elif w in SKIP_DEST:
                state[0] = True
            elif w in SYMBOL and visible():
                flush()
                emit(SYMBOL[w])
            continue
        if hexa is not None:
            if pending:
                pending -= 1
            elif visible():
                buf.append(int(hexa, 16))
            continue
        if sym is not None:
            if sym == b"*":
                star = True
                continue
            if pending:
                pending -= 1
                continue
            if visible():
                flush()
                emit({b"~": "\u00a0", b"_": "-", b"-": "", b"\n": "\n", b"\r": "\n"}.get(sym, sym.decode("latin-1")))
            continue
        if text is not None:
            if pending:
                cut = min(pending, len(text))
                pending -= cut
                text = text[cut:]
            if visible():
                buf.extend(text)
    flush()

    def joined(parts):                                  # joins \\u surrogate pairs
        return "".join(parts).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    text = joined(out)
    return text if is_html else _strike(text), joined(unseen).translate({6: None, 7: None}), is_html


def rtf_to_text(raw: bytes) -> tuple:
    """(visible text, hidden text) of a decompressed RTF body."""
    if not raw or not raw.lstrip().startswith(b"{\\rtf"):
        return "", ""
    text, hidden, is_html = _rtf_stream(raw)
    return html_to_text(text) if is_html else (text.strip("\n "), " ".join(hidden.split()))


# ── choice ────────────────────────────────────────────────────────────────────

@dataclass
class Body:
    text: str = ""
    source: str = "none"            # html, plain, rtf, none
    hidden: str = ""
    warnings: list = field(default_factory=list)


# control characters could steer a terminal that shows the note; Word writes a line break as \x0b
_CONTROLS = {**dict.fromkeys([*range(32), *range(0x7f, 0xa0)]), 9: "\t", 10: "\n", 11: "\n", 12: "\n", 0x85: "\n"}


def clean(text: str) -> str:
    """Line ends, trailing spaces and runs of empty lines: the same rules as the macro's CleanBody. Control characters are removed."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ").translate(_CONTROLS)
    text = "\n".join(l.replace("\t", "    ").rstrip(" ") for l in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n")


def _words(text: str) -> int:
    return len(re.findall(r"\w+", text))


def _has_words(html: str) -> bool:
    """Is there text besides tags, comments, styles and scripts? Blocks without an end count as text."""
    html = html.lower().replace("&nbsp;", " ")
    for start, end in (("<!--", "-->"), ("<style", "</style"), ("<script", "</script"), ("<title", "</title")):
        first, *others = html.split(start)
        html = first + "".join([o.partition(end)[2] if end in o else o for o in others])
    return bool(re.search(r"\w{2}", re.sub(r"<[^<>]*>", " ", html)))


def best_text(plain: str = "", html: str = "", rtf: bytes = b"") -> Body:
    """HTML first (it keeps tables and shows hidden text), plain text when the HTML gives clearly less, RTF last."""
    if plain and HTML_START.match(plain[:4000]):           # some Mac exports store HTML in the plain field
        html, plain = html or plain, ""
    result, warnings = Body(), []
    formatted = None                                        # (visible, hidden, source) of the formatted body
    try:
        if html and html.strip():
            formatted = (*html_to_text(html), "html")
            if not any(formatted[:2]) and _has_words(html):
                warnings.append("empty_body")
        elif rtf and (b"\\fromhtml1" in rtf[:4096] or re.search(rb"\\(?:v|webhidden)(?![a-z0-9])", rtf)):
            formatted = (*rtf_to_text(rtf), "rtf")          # the plain text beside it would show hidden parts as normal text
    except Exception:                                       # Python's parser gives up on some markup, depending on its version
        warnings.append("damaged_html")
        formatted = None
        if not plain.strip():
            formatted = (" ".join(re.sub(r"<[^<>]*>", " ", html).split()), "", "html")
    if formatted:
        text, hidden, source = formatted
        result = Body(clean(text), source if text or hidden else "none", hidden)
        if plain and _words(text) + _words(hidden) < 0.5 * _words(plain):
            result = Body(clean(plain), "plain", hidden)
            warnings = [w for w in warnings if w != "empty_body"] + ["html_shorter_than_plain"]
    if not result.text and plain and plain.strip() and not result.hidden:
        result = Body(clean(plain), "plain")
        warnings = [w for w in warnings if w != "empty_body"]
    if not result.text and not result.hidden and rtf:
        text, hidden = rtf_to_text(rtf)
        result = Body(clean(text), "rtf" if text or hidden else "none", hidden)
    if result.hidden:
        warnings.append("hidden_text")
        if not result.text:
            warnings.append("only_hidden_text")
    result.warnings = warnings
    return result


def joined(bodies: list) -> Body:
    """A mail made of several texts one after the other, such as a message and a footer added on the way."""
    bodies = [b for b in bodies if b.text or b.hidden or b.warnings]
    if len(bodies) < 2:
        return bodies[0] if bodies else Body()
    sources = list(dict.fromkeys(b.source for b in bodies if b.source != "none"))
    return Body("\n\n".join(b.text for b in bodies if b.text), sources[0] if len(sources) == 1 else "mixed",
                " ".join(b.hidden for b in bodies if b.hidden), list(dict.fromkeys(w for b in bodies for w in b.warnings)))
