# SPDX-License-Identifier: MIT
"""One Markdown note per mail, in the same format as the Outlook macro (macro/OutlookToMarkdown.bas):
the same ten front-matter fields in the same order, the same file name and the same ID."""
from __future__ import annotations

import hashlib
import json
import re
import zlib
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .model import Mail
from .safety import one_line, safe_file_part

SUBJECT_MAX = 80
LINKS_START, LINKS_END = "<!-- outlook_markdown:links -->", "<!-- /outlook_markdown:links -->"
_SECTION = re.compile(r"(?:\n*#{1,6}[ \t]*Linked mails[ \t]*\n\s*|\n+)?" + re.escape(LINKS_START) + r"(?:.*?" + re.escape(LINKS_END)
                      + r"|(?:\n[ ]*- .*)*)[ \t]*\n?", re.S)
_HEAD = re.compile(r"\ufeff?---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)
_KEY = re.compile(r"^([A-Za-z_][\w-]*):(?=\s|$)", re.M)
FIELDS = ("subject", "from", "date", "time", "category", "thread", "attachments", "tags", "summary", "action_items")
_PREFIX = re.compile(r"^(?:RE|AW|FWD|FW|WG)\s*:\s*", re.I)


def crc32_hex(text: str) -> str:
    return f"{zlib.crc32(text.encode('utf-8')) & 0xFFFFFFFF:08x}"


def identity(mail: Mail, body: str) -> str:
    """The key of a mail: its Message-ID, as in the macro, or a fingerprint of its content when it has none."""
    if mail.message_id:
        return mail.message_id
    when = (mail.sent or mail.received or mail.created)
    parts = [when.strftime("%Y%m%d%H%M%S") if when else "", (mail.sender.email or mail.sender.name).casefold(), mail.subject,
             " ".join(body.split())]
    return "fp:" + hashlib.sha256("\x1f".join(parts).encode("utf-8", "replace")).hexdigest()


def doc_id(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def assign_id(key: str, taken: dict) -> str:
    """CRC-32 of the key, as in the macro. If another mail already has that value, the key with '#2', '#3' ... is used."""
    uid, n = crc32_hex(key), 1
    while taken.get(uid, key) != key:
        n += 1
        uid = crc32_hex(f"{key}#{n}")
    taken[uid] = key
    return uid


def local_time(when, zone: str = ""):
    """The wall-clock time in the named zone, or in the zone of this computer."""
    if when is None:
        return None
    when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    return when.astimezone(ZoneInfo(zone) if zone else None)


def arrival(mail: Mail):
    return mail.received or mail.sent or mail.created


def strip_prefixes(subject: str) -> str:
    """'AW: WG: Re: Plan' -> 'Plan'; 'Software: update' stays."""
    text, before = subject.strip(), None
    while text != before:
        before, text = text, _PREFIX.sub("", text).strip()
    return text


def thread_name(topic: str, subject: str) -> str:
    return safe_file_part(strip_prefixes(topic.strip() or subject), SUBJECT_MAX)


def file_stem(when: datetime, subject: str, uid: str) -> str:
    stamp = when.strftime("%Y%m%d_%H%M%S") if when else "undated"
    part = safe_file_part(subject, SUBJECT_MAX)
    while len(part.encode("utf-8")) > 200:              # Linux allows 255 bytes; 80 Korean or Chinese characters need 240
        part = part[:-1].rstrip(". ")
    return f"{stamp}_{part}_{uid}"


def human_size(n: int) -> str:
    if n >= 1048576:
        return f"{int(n / 1048576 * 10 + 0.5) / 10:.1f} MB"
    return f"{int(n / 1024 + 0.5)} KB" if n >= 1024 else f"{n} B"


def tag(text: str) -> str:
    """Obsidian tag: letters, digits, '_', '-', '/'; never only digits."""
    out = re.sub(r"_{2,}", "_", re.sub(r"[^A-Za-z0-9_/\-À-\U0010ffff]", "_", text.strip()))
    return "t" + out if re.fullmatch(r"\d+", out) else out


def tags(category: str, when, categories) -> list:
    out = []
    dated = [f"y{when:%Y}", f"{when:%Y}-Q{(when.month + 2) // 3}"] if when else []
    for value in ["outlook", category, *dated, *categories]:
        t = tag(value)
        if t and t.casefold() not in {o.casefold() for o in out}:
            out.append(t)
    return out


def literal(value) -> str:
    """A JSON literal on one line, which is also valid YAML."""
    text = json.dumps(value, ensure_ascii=False)
    return re.sub("[\x7f\x85\u2028\u2029\ufeff]", lambda m: f"\\u{ord(m.group(0)):04x}", text)


def shown_attachments(rec: dict) -> list:
    return [f"{one_line(a['name'])} ({human_size(a['size'])})" for a in rec["attachments"] if not a["inline"]]


def _field(name: str, value: str) -> str:
    return f"{name}:{value}" if not value or value.startswith("\n") else f"{name}: {value}"


def defuse(content: str) -> str:
    """Text from strangers must not load pictures from the web or run code when the note is opened."""
    content = re.sub(r"<(?=/?[a-z][a-z0-9-]*(?:[\s/>]|$))", "&lt;", content, flags=re.I)       # every HTML tag; '<https://...>' and '<kim@example.org>' stay
    content = content.replace("![", "!\\[")               # also '![x][1]', '![a[b]](...)' and '![[...]]'
    content = re.sub(r"`(?=\s*\$?=)", "'", content)        # inline queries of note apps, such as `= ...` and `$= ...`
    content = content.replace("<!--", "&lt;!--")  # an open comment would hide the rest of the note
    return re.sub(r"^([ \t>]*(?:`{3,}|~{3,})[ \t]*)(?=dataview|templater|tasks|query|button|js|run-|meta-bind)", r"\1text ", content, flags=re.M | re.I)


def _no_marks(text: str) -> str:
    return text.replace("<!-- outlook_markdown:", "<! -- outlook_markdown:").replace("<!-- /outlook_markdown:", "<! -- /outlook_markdown:")


def render(rec: dict, content: str, own: dict = None) -> str:
    """The note without its 'Linked mails' section. `own` holds what the user wrote into the header (see user_fields)."""
    own = own or {}
    when = datetime.fromisoformat(rec["date_local"]) if rec["date_local"] else None
    thread = thread_name(rec["topic"], rec["subject"])
    head = [
        f"subject: {literal(rec['subject'])}",
        f"from: {literal(rec['from']['name'] or rec['from']['email'])}",
        f"date: {literal(when.strftime('%Y-%m-%d') if when else '')}",
        f"time: {literal(when.strftime('%H:%M') if when else '')}",
        f"category: {literal(rec['category'])}",
        f"thread: {literal(f'[[{thread}]]')}",
        f"attachments: {literal(shown_attachments(rec))}",
        f"tags: {literal(tags(rec['category'], when, rec['categories']))}",
        _field("summary", own.get("summary", '""')),
        _field("action_items", own.get("action_items", "[]")),
        *(_field(name, value) for name, value in own.items() if name not in FIELDS),
    ]
    return _no_marks("---\n" + "\n".join(head) + "\n---\n\n"
                     f"# {defuse(one_line(rec['subject'])) or '(no subject)'}\n\n**Thread:** [[{thread}]]\n\n## Content\n\n{defuse(content)}\n")


def user_fields(note: str):
    """The raw YAML of summary, action_items and every field the user added. None if the note has no readable header."""
    head = _HEAD.match(note)
    if not head:
        return None
    keys = list(_KEY.finditer(head.group(1)))
    found = {}
    for m, after in zip(keys, [*keys[1:], None]):
        value = head.group(1)[m.end():after.start() if after else len(head.group(1))].rstrip("\n" if after else "")
        if m.group(1) in ("summary", "action_items") or m.group(1) not in FIELDS:
            found[m.group(1)] = value[1:] if value.startswith(" ") else value
    return found if {"summary", "action_items"} & set(found) or "subject" in {m.group(1) for m in keys} else None


def header_text_value(note: str, name: str) -> str:
    """A text value of the header as the macro and this package write it, or ''."""
    head = _HEAD.match(note)
    m = re.search(rf'^{name}: (".*")$', head.group(1), re.M) if head else None
    try:
        return json.loads(m.group(1)) if m else ""
    except ValueError:
        return ""


def without_links(note: str) -> str:
    return _SECTION.sub("\n", note).rstrip("\n") + "\n" if LINKS_START in note else note


def with_links(note: str, lines: list) -> str:
    """The note with its 'Linked mails' section replaced, added or removed. Nothing else changes."""
    if not lines:
        return without_links(note)
    inner = f"{LINKS_START}\n" + "\n".join(lines) + f"\n{LINKS_END}"
    if LINKS_START not in note:
        return note.rstrip("\n") + f"\n\n## Linked mails\n\n{inner}\n"
    start = note.rindex(LINKS_START)                    # the heading above may have been changed by the user
    end = note.find(LINKS_END, start)
    if end >= 0:
        return note[:start] + inner + note[end + len(LINKS_END):]
    rest = re.sub(r"^(?:\n[ ]*- .*)*", "", note[start + len(LINKS_START):])
    return note[:start] + inner + (rest or "\n")


def wikilink(stem: str, label: str) -> str:
    label = " ".join(label.replace("|", "-").replace("[", "(").replace("]", ")").split())
    return f"[[{stem}|{label}]]" if label else f"[[{stem}]]"
