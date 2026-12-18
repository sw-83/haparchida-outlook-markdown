# SPDX-License-Identifier: MIT
"""Pages for people: one timeline per drawing, and an overview. Written again by every `brief` run."""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import library
from .notes import defuse, wikilink
from .safety import RESERVED, safe_file_part

MARK = "<!-- outlook_markdown:brief {} - written again by every brief run; put your own notes into another file -->"
_MARK = re.compile(r"<!-- outlook_markdown:brief ([0-9a-f]{12}) - [^\n]*-->\n")
READ_BY = {"rule": "fixed rule", "ai": "AI reading, check the mail"}


def _signed(lines: list) -> str:
    """A page with a checksum in its first line, which tells the tool's own page from one the user has written in."""
    text = "\n".join(lines) + "\n"
    return MARK.format(hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12]) + "\n" + text


def _untouched(path: Path) -> bool:
    data = path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
    m = _MARK.match(data)
    return bool(m) and hashlib.sha256(data[m.end():].encode("utf-8", "replace")).hexdigest()[:12] == m.group(1)


def _link(stem: str, label: str) -> str:
    """A link to a note; a file name with a code mark in it could start a query, so its label stands alone."""
    label = label.replace("\\", "/")
    return _cell(label) if "`" in stem else wikilink(stem, _cell(label)).replace("\\|", "|").replace("|", "\\|")


def _cell(text: str) -> str:
    text = defuse(" ".join(text.split())).replace("\\|", "|").replace("|", "\\|")
    text = re.sub(r"<(?=/?[a-z])", "&lt;", text, flags=re.I).replace("![[", "!\u200b[[").replace("%%", "%\u200b%")
    return text


def _who(p: dict) -> str:
    name = p["name"] or p["email"] or "unknown"
    return f"{name} ({p['role']})" if p["role"] else name


def _says(s: dict, entry: dict) -> str:
    text = f"{s['key']} {s['value']}"
    if s["key"] != "revision" and s["revision"]:
        text += f" for revision {s['revision']}"
    known = entry["revisions"].get(s["revision"], {}).get("status") or (entry["status"] if s["revision"] in ("", entry["revision"]) else "")
    if s["key"] == "status" and known and known != s["value"]:
        text += f" (register: {known})"
    if s["applies_from"]:
        text += f", from {s['applies_from']}"
    if s["approver"] is False:
        text += " [this sender may not approve]"
    return text


def _row(b: dict, cid: str, entry: dict) -> str:
    mine = [s for s in b["statements"] if s["container"] == cid]
    to = ", ".join(_who(p) for p in b["to"][:3]) + (f" and {len(b['to']) - 3} more" if len(b["to"]) > 3 else "")
    quotes = list(dict.fromkeys(s["quote"] for s in mine))
    says = "; ".join(_says(s, entry) for s in mine) or "names the drawing"
    if b["summary"]:
        says += f". AI summary: {b['summary']}"
    how = ", ".join(dict.fromkeys(READ_BY[s["read_by"]] for s in mine)) or next(c["found_by"] for c in b["containers"] if c["id"] == cid)
    if quotes:
        how += ": " + " / ".join(f"\"{q}\"" for q in quotes)
    link = _link(b["note"].rpartition("/")[2].removesuffix(".md"), b["subject"] or b["mail_id"])
    return f"| {b['sent'][:10] or 'no date'} | {_cell(_who(b['from']) + ' to ' + to)} | {_cell(says)} | {_cell(how)} | {link} |"


def page(cid: str, rows: list, register) -> str:
    entry = register.drawings.get(cid) or {"title": "", "revision": "", "status": "", "revisions": {}}
    head = [f"# {defuse(cid)}", ""]
    if cid in register.drawings:
        parts = [entry["title"], f"revision {entry['revision']}" if entry["revision"] else "", f"status {entry['status']}" if entry["status"] else ""]
        head.append(f"In the hub's register ({register.synced[:10] or 'no date'}): {defuse(', '.join(p for p in parts if p)) or 'known'}.")
    elif register.drawings:
        head.append("Not in the hub's register.")
    head += ["What the mails say, oldest first. This is information, not a decision: open the mail before you rely on a line.", "",
             "| Sent | From and to | Says | Read by | Mail |", "|---|---|---|---|---|"]
    return _signed([*head, *(_row(b, cid, entry) for b in rows)])


def _place(folder: Path, name: str, taken: set) -> tuple:
    """(free file name for a page, was a file of the user in the way?). What the user wrote or changed is never replaced."""
    base = safe_file_part(name, 100)
    base = f"_{base}" if base.partition(".")[0].upper() in RESERVED else base
    stem, n, kept = base, 1, False
    while True:
        path = folder / f"{stem}.md"
        own = path.exists() and not _untouched(path)
        if stem.casefold() not in taken and not own:    # taken: another ID gives the same file name
            return stem, kept
        kept |= own
        n += 1
        stem = f"{base}_{n}"


def _own_name(path: Path) -> bool:
    """Has the page still the name this tool gave it? A copy under another name belongs to the user."""
    heading = re.search(r"^# (.*)$", path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n"), re.M)
    base = safe_file_part(heading.group(1), 100) if heading else ""
    return bool(base) and re.fullmatch(rf"_?{re.escape(base)}(?:_\d+)?", path.stem, re.I) is not None


def write(folder: Path, briefs: list, register) -> tuple:
    """Writes the pages and takes away pages of earlier runs that no mail belongs to any more. Returns (number of drawings,
    number of files of the user that were in the way and stayed)."""
    by_drawing = defaultdict(list)
    for b in briefs:
        for c in b["containers"]:
            by_drawing[c["id"]].append(b)
    stems, taken, kept, drawings = {}, set(), 0, folder / "drawings"
    for cid in sorted(by_drawing):
        stems[cid], own = _place(drawings, cid, taken)
        taken.add(stems[cid].casefold())
        kept += own
        library.write_if_changed(drawings / f"{stems[cid]}.md", page(cid, by_drawing[cid], register))
    for p in drawings.glob("*.md") if drawings.is_dir() else ():
        if p.stem.casefold() not in taken and _untouched(p) and _own_name(p):
            p.unlink()
    lines = ["# Drawings in the mails", "", "| Drawing | Title | Mails | Statements | Last mail |", "|---|---|---|---|---|"]
    for cid, rows in sorted(by_drawing.items(), key=lambda kv: (kv[1][-1]["sent"], kv[0]), reverse=True):
        count = sum(s["container"] == cid for b in rows for s in b["statements"])
        lines.append(f"| {_link(stems[cid], cid)} | {_cell(register.drawings.get(cid, {}).get('title', ''))} | {len(rows)} | {count} "
                     f"| {rows[-1]['sent'][:10] or 'no date'} |")
    topics = Counter(b["labels"]["topic"] for b in briefs if b["labels"].get("topic"))
    if topics:
        lines += ["", "# Topics (AI reading)", "", "| Topic | Mails |", "|---|---|", *(f"| {_cell(t)} | {n} |" for t, n in sorted(topics.items(), key=lambda t: (-t[1], t[0])))]
    stem, own = _place(folder, "overview", set())
    library.write_if_changed(folder / f"{stem}.md", _signed(lines))
    return len(by_drawing), kept + own
