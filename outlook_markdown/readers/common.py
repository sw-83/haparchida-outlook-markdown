# SPDX-License-Identifier: MIT
"""Small helpers shared by the readers."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from email.header import decode_header
from email.utils import getaddresses, parsedate_to_datetime

from ..model import Person

IMAGE = re.compile(r"\.(png|jpe?g|gif|bmp|emf|wmf)$", re.I)
INLINE_LIMIT = 102400           # bytes; the macro uses the same limit


def message_id(value: str) -> str:
    """'<id>' with angle brackets, as Outlook stores it. Mac archives leave the brackets out."""
    text = re.sub(r"\s+", "", value or "")
    m = re.search(r"<([^<>]+)>", text)
    core = m.group(1) if m else text.strip("<>")
    return f"<{core}>" if core else ""


def message_ids(value: str) -> list:
    found = re.findall(r"<([^<>]+)>", re.sub(r"\s+", " ", value or ""))
    items = found or re.split(r"[\s,]+", value or "")
    cleaned = ("".join(i.split()) for i in items if "@" in i)
    return list(dict.fromkeys(f"<{i}>" for i in cleaned))


# Mail programs often name an old character set and use its larger Windows version.
WIDER = {"iso-8859-1": "cp1252", "latin-1": "cp1252", "latin1": "cp1252", "us-ascii": "utf-8", "ascii": "utf-8", "iso-8859-9": "cp1254",
         "iso-8859-11": "cp874", "tis-620": "cp874", "ks_c_5601-1987": "cp949", "ks_c_5601": "cp949", "euc-kr": "cp949", "gb2312": "gb18030",
         "gbk": "gb18030", "shift_jis": "cp932", "shift-jis": "cp932", "big5": "cp950", "utf8mb4": "utf-8", "unicode-1-1-utf-8": "utf-8"}


# Python can "decode" these, but no mail is written in them; punycode takes minutes for a megabyte.
NO_CHARSET = {"punycode", "idna", "unicodeescape", "rawunicodeescape", "undefined", "unicodeinternal", "mbcs", "oem"}


def decode_text(raw: bytes, codec: str = "") -> str:
    """Bytes to text: the named codec (or its wider Windows version) if it fits, else UTF-8, else Windows-1252."""
    named = codec.strip().lower()
    codec = "" if re.sub(r"[^a-z0-9]", "", named) in NO_CHARSET else WIDER.get(named, named)
    for name in (codec, "utf-8"):
        if name:
            try:
                return _whole(raw.decode(name))
            except (LookupError, UnicodeError, ValueError):
                continue
    return _whole(raw.decode(codec if codec not in ("", "utf-8") and _known(codec) else "cp1252", "replace"))


def _whole(text: str) -> str:
    """Half characters, which some character sets can name, cannot be written to a file."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _known(codec: str) -> bool:
    try:
        b"x".decode(codec)
        return True
    except (LookupError, UnicodeError, ValueError):
        return False


def header_text(value) -> str:
    """A header value with its encoded words decoded; never raises."""
    if value is None:
        return ""
    text = str(value)
    try:
        parts = decode_header(text)
    except Exception:                                   # malformed encoded words: keep the raw text
        return " ".join(text.split())
    out = "".join(p if isinstance(p, str) else decode_text(p, "" if c in (None, "unknown-8bit") else c) for p, c in parts)
    out = _CONTROL.sub("", out.encode("utf-8", "surrogateescape").decode("utf-8", "replace"))
    return " ".join(out.split())


_CONTROL = re.compile("[\x00-\x08\x0e-\x1b\x7f]")        # cannot be seen, and stop programs that read the notes or tables
_ENTRY = re.compile(r'(?:"(?:\\.|[^"\\])*"|\((?:\\.|[^()\\])*\)|<[^<>]*>|[^,;"(<]|["(<])+')


def _addresses(value: str) -> list:
    """[(name, address)] of one header. Python's own reader comes first; newer versions return nothing for the whole header when
    one entry is unusual ('a@b.c <a@b.c>', 'a@b.c; d@e.f'), so then each entry is read by itself."""
    try:
        found = [(n, a.strip()) for n, a in getaddresses([value])]
    except (RecursionError, ValueError, IndexError):    # thousands of brackets
        found = []
    entries = []
    for entry in _ENTRY.findall(value):
        entry = re.sub(r"^\s*[^@<>\":]*:", "", entry).strip()      # the name of a group: 'Team: a@b.c, d@e.f;'
        inside = re.findall(r"<\s*([^<>\s]+@[^<>\s]+)\s*>", entry)
        if inside:
            entries.append((entry[:entry.rindex("<")].strip(), inside[-1]))
        elif (m := re.search(r"[^\s()<>\",;:]+@[^\s()<>\",;:]+", re.sub(r'"[^"]*"|\([^()]*\)', " ", entry))):
            entries.append((" ".join(re.findall(r"\(([^()]*)\)", entry)), m.group(0)))
    same = sorted(a.casefold() for _n, a in found if "@" in a) == sorted(a.casefold() for _n, a in entries)
    return found if same else entries


def people(values) -> list:
    """Persons of address headers. Encoded names are decoded after splitting, so a comma in a name is harmless."""
    out = []
    for name, address in [pair for v in values if v for pair in _addresses(" ".join(str(v).split()))]:
        name = header_text(name).strip("'\" ")
        address = address.strip() if "@" in address else ""
        if name or address:
            out.append(Person("" if name.casefold() == address.casefold() else name, address))
    return out


def parse_date(value):
    """UTC time of a mail date header, or None. A date without a zone is taken as UTC."""
    try:
        when = parsedate_to_datetime(str(value))
        when = when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when
        return plausible(when.astimezone(timezone.utc))
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def plausible(when):
    """Placeholder dates (1601, 4501) mean 'no date' in Outlook files."""
    if not isinstance(when, datetime) or not 1971 <= when.year <= 2200:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def is_inline(name: str, size: int, content_id: str, hidden: bool = False) -> bool:
    """Signature logos and pictures pasted into the text: the macro's rule."""
    return hidden or bool(content_id and IMAGE.search(name or "") and size <= INLINE_LIMIT)
