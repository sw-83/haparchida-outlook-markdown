# SPDX-License-Identifier: MIT
"""Mail briefs: what each mail says about which drawing, with the exact words and the dates.

A brief is information for people. It is not a card of the haparchida series, holds no confidence and settles nothing.
The fixed rules (rules.py) read only clear sentences; what they leave open can be read by a local model (local_llm.py).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import library, timeline
from .converter import BRIEFS, Refused, check_hub, check_output
from .rules import REVISION, Finder, Reader, parts
from .safety import git_root
from .settings import ROLE_NAMES, ROLES, SETTINGS, STATUS, Register, load, party, suggest

BRIEF_SCHEMA, CONTEXT_SCHEMA = "outlook_markdown.brief/1", "outlook_markdown.context/1"
CONTEXT_FILE, SEEN, MAX_HUB_BYTES = "mail_context.jsonl", "seen.json", 16 * 1024 * 1024
SKIP_ROLES = {"auto_reply", "meeting"}


def _day(text: str) -> str:
    return text if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", text or "") else ""


def sent_time(rec: dict) -> str:
    return _day(rec["sent_utc"]) or _day(rec["received_utc"])


def person(settings: dict, p: dict) -> dict:
    return {"name": p["name"], "email": p["email"], "role": party(settings, p["email"])["role"]}


def brief(rec: dict, reader: Reader, earlier: list) -> dict:
    """The brief of one mail by the fixed rules. `earlier`: the drawings its conversation named before."""
    finder, sent, text = reader.finder, sent_time(rec), rec["main_text"]
    named, statements = {}, []

    def note(found, how=None):
        for cid, _rev, by in found:
            named.setdefault(cid, how or by)
        return found
    for a in rec["attachments"]:
        for cid, rev, _how in note([] if a["inline"] else finder.attachment(a["name"]), "attachment"):
            if rev and rec["role"] not in SKIP_ROLES:
                statements.append({"container": cid, "found_by": "attachment", "revision": rev, "quote": a["name"], "applies_from": "",
                                   "read_by": "rule", "key": "revision", "value": rev})
    note(finder.find(rec["subject"]), "subject")
    told = parts(text)
    for sentence, _alone in told:
        note(finder.find(sentence))
    if not named:
        note([(cid, "", "") for cid in earlier], "conversation")
    only = [(cid, "", how) for cid, how in named.items()] if len(named) == 1 else []
    if only and reader.names_another(f"{rec['subject']}\n{text}", only[0][0]):
        only = []
    if rec["role"] not in SKIP_ROLES:
        if rec["role"] == "new":                        # 'RE: ... issued for review' repeats what another mail said
            statements += reader.read(rec["subject"], [], sent, subject=True)
        for sentence, alone in told:
            statements += reader.read(sentence, only, sent) if alone else []
    return finish(rec, reader.settings, named, statements)


def finish(rec: dict, settings: dict, named: dict, statements: list) -> dict:
    """Adds people, dates and the right to approve; keeps each statement once, the fixed rule before the model."""
    once, approves = {}, party(settings, rec["from"]["email"])["may_approve"]
    by_rule = {(s["container"], s["key"], s["revision"]) for s in statements if s["read_by"] == "rule"}
    statements = [s for s in statements if s["read_by"] == "rule" or (s["container"], s["key"], s["revision"]) not in by_rule]
    for s in sorted(statements, key=lambda s: s["read_by"] != "rule"):
        needs = (s["key"] == "status" and s["value"] == "published") or (s["key"] == "suitability" and not s["value"].startswith("S"))
        once.setdefault((s["container"], s["key"], s["value"], s["revision"]), {**s, "approver": approves if needs else None})
    kept = list(once.values())
    kept = [s for s in kept if s["revision"] or not any(
        o["revision"] and (o["container"], o["key"], o["value"]) == (s["container"], s["key"], s["value"]) for o in kept)]
    return {"schema": BRIEF_SCHEMA, "mail_id": rec["id"], "doc_id": rec["doc_id"], "note": rec["note"], "thread_id": rec["thread_id"],
            "sent": sent_time(rec), "first_read": "", "subject": rec["subject"], "from": person(settings, rec["from"]),
            "to": [person(settings, p) for p in [*rec["to"], *rec["cc"]]], "summary": "", "labels": {}, "model": "",
            "containers": [{"id": cid, "found_by": how} for cid, how in named.items()], "statements": kept}


def build(recs: list, reader: Reader) -> tuple:
    """(mail ID -> brief for every mail, IDs of mails that could not be read), in time order so that a conversation knows the
    drawings named before."""
    out, odd, threads = {}, [], {}
    for rec in sorted(recs, key=lambda r: (sent_time(r) or "9999", r["id"])):
        before = threads.setdefault(rec["thread_id"], [])
        try:
            b = brief(rec, reader, before)
        except Exception:                               # one odd mail must not stop the others; it is counted and named
            odd.append(rec["id"])
            b = finish(rec, reader.settings, {}, [])
        found = [c["id"] for c in b["containers"] if c["found_by"] != "conversation"]
        if found:
            threads[rec["thread_id"]] = found           # the last drawings that were named are the ones being talked about
        out[rec["id"]] = b
    return out, odd


def with_reading(rec: dict, b: dict, reading: dict, reader: Reader) -> dict:
    """The brief with what the local model read: summary, labels, and the statements that stand up to the checks."""
    from .local_llm import accept
    extra = []
    for s in accept(rec, reading, reader):
        counts, since = reader.in_time(s["quote"], b["sent"])
        if counts:
            extra.append({**s, "applies_from": since})
    named = {c["id"]: c["found_by"] for c in b["containers"]}
    for s in extra:
        s["found_by"] = named.setdefault(s["container"], "model")
    return {**finish(rec, reader.settings, named, b["statements"] + extra), "summary": reading["summary"],
            "labels": {k: reading[k] for k in ("topic", "discipline", "type") if reading[k]}, "model": reading["model"]}


# ── the extract for the hub ───────────────────────────────────────────────────
_SUITABLE = re.compile(r"S[0-7]|A[1-9]\d?|B[1-9]\d?|CR")
_HUB_REVISION = re.compile(r"[A-Za-z]{1,2}|[A-Za-z]{0,3}\d{1,4}(?:[.-]\d{1,3})?")             # what the hub accepts as a revision


def role_name(text: str) -> str:
    """The role as the hub knows it, from a closed list; 'other' for everything else, so that no name gets through."""
    text = " ".join(re.sub(r"[^\w ]", " ", text.casefold()).split())
    return text if text in ROLES or not text else ROLE_NAMES.get(text, "other")


def context_rows(briefs: list, register: Register) -> tuple:
    """(rows of mail_context.jsonl, number left out). No names, addresses, subjects or words of the mail: the hub may pass
    its data on to an AI assistant. Only drawings of the register, and only values of a known form."""
    rows, left = [], 0
    for b in briefs:
        for n, s in enumerate(b["statements"], 1):
            entry, rev, value = register.drawings.get(s["container"]), s["revision"], s["value"]
            usable = entry is not None and re.fullmatch(r"[^\s/\\@]{1,120}", s["container"]) and n < 10000 and (
                not rev or (_HUB_REVISION.fullmatch(rev) and (rev in entry["revisions"] or REVISION.fullmatch(rev)))) and (
                value in STATUS if s["key"] == "status" else _SUITABLE.fullmatch(value) if s["key"] == "suitability" else value == rev != "")
            if not usable:
                left += 1
                continue
            rows.append({"schema": CONTEXT_SCHEMA, "kind": "statement", "id": f"{b['mail_id']}-{n}", "mail_id": b["mail_id"], "sent": b["sent"],
                         "imported": b["first_read"], "applies_from": s["applies_from"], "from_role": role_name(b["from"]["role"]),
                         "to_roles": sorted({role_name(p["role"]) for p in b["to"]} - {""})[:20], "container": s["container"], "revision": rev,
                         "key": s["key"], "value": value, "approver": s["approver"], "read_by": s["read_by"]})
    rows.sort(key=lambda r: (r["sent"], r["id"]))
    summary = {"schema": CONTEXT_SCHEMA, "kind": "summary", "mails": len(briefs), "statements": len(rows),
               "last_mail": max((b["sent"] for b in briefs), default="")}
    return [summary, *rows], left


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ── one run ───────────────────────────────────────────────────────────────────

def _first_read(folder: Path, ids: list) -> dict:
    """When each mail was first seen here: an old archive that arrives late must not look as if it had been known.
    Both files hold it, so a damaged one is made good from the other. Mails that are not there now keep their date."""
    known = [(b.get("mail_id"), b.get("first_read")) for b in library.rows(folder / "briefs.jsonl")[0]]
    try:
        kept = json.loads((folder / SEEN).read_text(encoding="utf-8"))
        known += kept.items() if isinstance(kept, dict) else []
    except (FileNotFoundError, ValueError, RecursionError):
        pass
    seen, today = {}, now()
    for i, day in known:
        if isinstance(i, str) and isinstance(day, str) and _day(day):
            seen[i] = min(day, seen.get(i, day))
    return dict(sorted({**dict.fromkeys(ids, today), **seen}.items()))


def run(out: Path, registry: Path = None, hub_dir: Path = None, init: bool = False, llm: str = "", llm_url: str = "", model: str = "",
        everything: bool = False, since: str = "", log=lambda text: None) -> dict:
    """Writes `_briefs/`, and the extract for the hub if a hub folder is given. Returns counts for the command line."""
    from . import local_llm
    check_output(out)
    if hub_dir is not None:
        check_hub(out, hub_dir)
        repo = git_root(hub_dir)
        if repo is not None:
            raise Refused(f"the hub folder {hub_dir} is inside a git repository; choose a project outside of it")
        if registry is None:
            raise Refused("--hub-dir needs --context <project>/_orchestrator/registry.json: the hub gets only drawings it knows")
    recs = library.read_jsonl(out / library.LIBRARY / "mails.jsonl")
    if not recs:
        raise Refused(f"{out} holds no converted mails. Run convert first")
    folder, register = out / BRIEFS, Register(registry)
    if hub_dir is not None and not register.drawings:
        raise Refused(f"{registry.name} holds no drawing yet. Run the hub's sync first, or leave out --hub-dir")
    config = folder / SETTINGS
    if init:
        if config.exists():
            return {"init": [f"{config} is there already and was kept"]}
        made, notes = suggest(recs, register)
        library.write_if_changed(config, json.dumps(made, ensure_ascii=False, indent=2) + "\n")
        return {"init": [f"{config} written. Check it, then run brief again.", *notes]}
    settings = load(config)
    reader = Reader(settings, Finder(register, settings["container_pattern"]))
    seen = _first_read(folder, [r["id"] for r in recs])
    library.write_if_changed(folder / SEEN, json.dumps(seen, indent=0) + "\n")      # before the model: a long run may be interrupted
    (found, odd), counts = build(recs, reader), None
    if llm:
        client = local_llm.Client(llm, llm_url, model)
        counts = local_llm.read(recs, found, reader, client, folder, everything, since, log)
    readings = local_llm.load(folder)[0]                # also used when the model is off: what was read once stays
    for rec in recs if readings else ():
        reading = local_llm.find(readings, rec)
        if reading and rec["id"] not in odd:
            try:
                found[rec["id"]] = with_reading(rec, found[rec["id"]], reading, reader)
            except Exception:
                odd.append(rec["id"])
    rows = [b for b in found.values() if b["containers"] or b["statements"] or b["model"]]
    for b in rows:
        b["first_read"] = seen[b["mail_id"]]
    rows.sort(key=lambda b: (b["sent"], b["mail_id"]))
    library.write_if_changed(folder / "briefs.jsonl", library.jsonl(rows))
    pages, kept = timeline.write(folder, rows, register)
    roles = {p.get("role", "") for p in settings["parties"].values()}
    result = {"mails": len(recs), "briefs": len(rows), "statements": sum(len(b["statements"]) for b in rows), "drawings": pages, "odd": odd,
              "pages_kept": kept, "roles_missing": not any(roles), "llm": counts,
              "ai_statements": sum(s["read_by"] == "ai" for b in rows for s in b["statements"])}
    if hub_dir is not None:
        lines, left = context_rows(rows, register)
        lines[0]["mails"] = len(recs)
        lines[0]["last_mail"] = max((sent_time(r) for r in recs), default="")
        text = library.jsonl(lines)
        if len(text.encode("utf-8", "replace")) > MAX_HUB_BYTES:
            raise Refused(f"{CONTEXT_FILE} would be larger than the hub reads ({MAX_HUB_BYTES // 2**20} MB); split the archive by project")
        library.write_if_changed(hub_dir / CONTEXT_FILE, text)
        result.update(hub=len(lines) - 1, hub_left=left, hub_other=sorted(r for r in roles if role_name(r) == "other" != r.strip().casefold()))
    return result
