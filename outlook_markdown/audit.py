# SPDX-License-Identifier: MIT
"""Checks an output folder: do the notes, the records and the link tables fit together? Changes nothing."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

from . import library
from .briefs import SEEN, _day
from .converter import ATTACHMENTS, BRIEFS, _existing_notes
from .local_llm import READINGS, unreadable as readings


def audit(out: Path) -> list:
    """Problems as lines of text; empty when everything fits."""
    lib, found = out / library.LIBRARY, []
    try:
        recs = library.read_jsonl(lib / "mails.jsonl")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return [f"mails.jsonl is damaged ({type(exc).__name__}, line {getattr(exc, 'lineno', '?')})"]
    if not recs:
        return ["no records: _library/mails.jsonl is missing or empty"]
    ids = [r["id"] for r in recs]
    if len(set(ids)) != len(ids):
        found.append(f"{len(ids) - len(set(ids))} record(s) share an id")
    present = _existing_notes(out)
    missing = [i for i in ids if i not in present]
    if missing:
        found.append(f"{len(missing)} note(s) are missing, e.g. id {missing[0]}; run convert again to write them")
    stray = [p for i, p in present.items() if i not in set(ids)]
    if stray:
        found.append(f"{len(stray)} note(s) have no record, e.g. {stray[0].relative_to(out).as_posix()} (exported by the macro, perhaps)")
    moved = sum(present[r["id"]].relative_to(out).as_posix() != r["note"] for r in recs if r["id"] in present)
    if moved:
        found.append(f"{moved} note(s) were moved or renamed; run convert again to update the links")
    stems = {p.stem for p in present.values()}
    broken = 0
    for p in present.values():
        text = p.read_text(encoding="utf-8", errors="replace")
        section = re.search(re.escape("<!-- outlook_markdown:links -->") + "(.*?)" + re.escape("<!-- /outlook_markdown:links -->"), text, re.S)
        broken += sum(m not in stems for m in re.findall(r"\[\[([^\]|]+)\|", section.group(1))) if section else 0
    if broken:
        found.append(f"{broken} link(s) between notes lead nowhere")
    try:
        with (lib / "nodes.csv").open(encoding="utf-8", newline="") as fh:
            nodes = {row["id"] for row in csv.DictReader(fh)}
        with (lib / "edges.csv").open(encoding="utf-8", newline="") as fh:
            bad = sum(row["source"] not in nodes or row["target"] not in nodes for row in csv.DictReader(fh))
        if bad:
            found.append(f"edges.csv has {bad} link(s) to unknown nodes")
    except (OSError, KeyError, csv.Error) as exc:
        found.append(f"nodes.csv or edges.csv cannot be read ({type(exc).__name__})")
    found += _briefs(out / BRIEFS, present)
    for p in sorted((out / ATTACHMENTS).glob("*")) if (out / ATTACHMENTS).is_dir() else []:
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() != p.stem:
            found.append(f"attachment {p.name} was changed after it was saved")
    return found


def _briefs(folder: Path, present: dict) -> list:
    """Problems of the mail briefs. `brief` makes everything here good again, but for the user's own settings."""
    if not folder.is_dir():
        return []
    found = []
    told, bad = library.rows(folder / "briefs.jsonl")
    good = [b for b in told if isinstance(b.get("mail_id"), str) and isinstance(b.get("note"), str)]
    if bad or len(good) < len(told):
        found.append(f"_briefs/briefs.jsonl has {bad + len(told) - len(good)} damaged line(s); run brief again")
    lost = sum(b["mail_id"] not in present for b in good)
    if lost:
        found.append(f"{lost} brief(s) belong to mails that are not here; run brief again")
    moved = sum(present[b["mail_id"]].stem != Path(b["note"]).stem for b in good if b["mail_id"] in present)
    if moved:
        found.append(f"{moved} brief(s) link to a note that was renamed; run convert, then brief")
    try:
        seen = json.loads((folder / SEEN).read_text(encoding="utf-8"))
        if not isinstance(seen, dict) or not all(isinstance(v, str) and _day(v) for v in seen.values()):
            found.append(f"_briefs/{SEEN} is damaged; run brief again")
    except FileNotFoundError:
        if told:
            found.append(f"_briefs/{SEEN} is missing; run brief again")
    except (OSError, ValueError, RecursionError):
        found.append(f"_briefs/{SEEN} is damaged; run brief again")
    bad = readings(folder)
    if bad:
        found.append(f"_briefs/{READINGS} has {bad} unreadable line(s); they are ignored, and brief --llm reads those mails again")
    return found
