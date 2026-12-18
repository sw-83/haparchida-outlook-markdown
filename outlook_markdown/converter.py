# SPDX-License-Identifier: MIT
"""Archive to notes and library. Reading is streamed; notes that exist already are kept."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from . import __version__, library, mail_parts, notes, readers, threads
from .body import best_text, joined
from .model import ArchiveError, Mail, Skipped
from .safety import MAX_ATTACHMENT_BYTES, git_root, is_discard_folder, safe_extension, safe_folder_name

NOTES, ATTACHMENTS, BRIEFS, REPORT, PROBLEMS = "notes", "attachments", "_briefs", "report.json", "problems.csv"
DEFAULT_CATEGORY = "uncategorized"
OTHER = " other:"                       # in the key of a mail that shares its Message-ID with a different mail
ID_AT_END = re.compile(r"_([0-9a-f]{8})\.md$")
CODE = re.compile(r"[a-z]|[a-z]{0,3}\d+")     # a word of a mail that is a revision, a number or a date
QUIET_WARNINGS = {"hidden_text"}        # shown in the note itself, not a problem


@dataclass
class Options:
    folders: list = field(default_factory=list)
    include_discarded: bool = False
    since: date = None
    until: date = None
    category: str = ""                                  # "": keep what a note has, else uncategorized
    timezone: str = ""
    attachments: str = "none"                           # none, save
    full_body: bool = False
    overwrite: bool = False
    dry_run: bool = False
    hub_dir: Path = None


class Refused(Exception):
    """The output folder must not be used."""


def check_output(path: Path) -> None:
    repo = git_root(path)
    for name in (NOTES, library.LIBRARY, ATTACHMENTS, BRIEFS):  # a repository may also start below the output folder
        if repo is None and (path / name).is_dir():
            repo = git_root(path / name) or next((g.parent for g in (path / name).rglob(".git")), None)
    if repo is not None:
        raise Refused(f"{path} is inside a git repository. Mail holds personal data that could be committed and published; "
                      "choose a folder outside of it")
    if path.exists() and not path.is_dir():
        raise Refused(f"{path} is a file, not a folder")


def check_hub(out: Path, hub: Path) -> None:
    """With all notes and the hub copies in one project, cde-json would link every mail twice."""
    out, hub = (Path(os.path.realpath(p)) for p in (out, hub))
    shown, (out, hub) = (out, hub), (Path(str(p).casefold()) for p in (out, hub))      # macOS and Windows ignore the letter case
    project = hub.parent.parent if list(hub.parts[-2:]) == ["raw", "mail"] else hub
    if project == out or project in out.parents or out in hub.parents:
        raise Refused(f"the output folder {shown[0]} and the hub folder {shown[1]} belong to the same project. "
                      "Choose an output folder outside the project, or its mails are linked twice")


def wanted_folder(folder: str, opts: Options) -> str:
    """'' if the folder is wanted, else why not."""
    if opts.folders:
        parts = [p.casefold() for p in folder.split("/")]
        for w in opts.folders:
            w = [p.casefold() for p in w.strip("/").split("/")]
            if any(parts[i:i + len(w)] == w for i in range(len(parts) - len(w) + 1)):
                return ""
        return "other folder"
    return "deleted, junk, drafts or outbox" if is_discard_folder(folder) and not opts.include_discarded else ""


def _utc(when) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else ""


def _load(a) -> bytes:
    """The content of an attachment, or None with the reason in a.problem. Sets size and hash."""
    if a.load is None or a.problem:
        return None
    try:
        if a.size > MAX_ATTACHMENT_BYTES:
            raise ValueError("too large")
        data = a.load()
        a.size, a.sha256 = len(data), hashlib.sha256(data).hexdigest()
        return data
    except Exception as exc:
        a.problem = "too large" if str(exc) == "too large" else f"unreadable ({type(exc).__name__})"
        return None


def _text_of(mail: Mail):
    return joined([best_text(p, h) for p, h in mail.texts]) if mail.texts else best_text(mail.plain, mail.html, mail.rtf)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8", "replace")).hexdigest()[:16]


def record(mail: Mail, key: str, body, parsed: dict, archive: str, opts: Options) -> dict:
    """The complete record of one mail; links between mails are added later."""
    atts = [a.as_dict() for a in mail.attachments]
    when = notes.local_time(notes.arrival(mail), opts.timezone)
    return {
        "schema": library.MAIL_SCHEMA, "id": "", "doc_id": notes.doc_id(key), "slug": "", "note": "", "key": key,
        "message_id": mail.message_id, "in_reply_to": mail.in_reply_to, "references": mail.references,
        "conversation_index": mail.conversation_index, "thread_id": "", "subject": mail.subject, "topic": mail.topic,
        "from": mail.sender.as_dict(), "to": [p.as_dict() for p in mail.to], "cc": [p.as_dict() for p in mail.cc],
        "bcc": [p.as_dict() for p in mail.bcc], "date_local": when.replace(tzinfo=None, microsecond=0).isoformat() if when else "",
        "sent_utc": _utc(mail.sent), "received_utc": _utc(mail.received), "category": opts.category or DEFAULT_CATEGORY,
        "categories": mail.categories, "importance": mail.importance, "found_in": [{"archive": archive, "folder": mail.folder}],
        "item": mail.locator, "attachments": atts, "containers": library.containers(mail.subject, atts), "body_source": body.source,
        "hidden_text": body.hidden, "warnings": mail.warnings + body.warnings, "fingerprint": _fingerprint(body.text),
        "full_body": opts.full_body, "text": parsed["own"], "quoted_parts": parsed["segments"],
    }


def _quoted(parts: list) -> str:
    out = []
    for p in parts:
        head = [f"{label}: {p[k]}" for label, k in (("From", "from"), ("Sent", "date"), ("To", "to"), ("Subject", "subject")) if p[k]]
        out.append("\n".join(head) + ("\n\n" if head else "") + p["text"])
    return "\n\n".join(out)


def content(rec: dict, body_text: str = None) -> str:
    """What the note shows: the sender's own text, or everything for a plain forward and with --full-body.
    Without `body_text` (the mail was not read again) the quoted mails are put together from the record."""
    if rec["text"].strip() and not rec["full_body"]:
        return rec["text"]
    return body_text if body_text is not None else "\n\n".join(filter(None, [rec["text"], _quoted(rec["quoted_parts"])]))


def _bag(own: str, segments: list) -> Counter:
    text = own if own.strip() else "\n".join(p["text"] for p in segments)
    text = re.sub(r"^[ \t>]*(?:\d{1,3}|[a-zA-Z]|[ivx]{1,5})[.)][ \t]", " ", text, flags=re.M)      # list numbers differ between the formats of one mail
    return Counter(mail_parts.norm_text(re.sub(r"https?://\S+", " ", text)).split())


_DECIDES = {mail_parts.fold(w) for w in (               # one of these words more or less, and the mail says something else
    "not no nicht kein keine never nie approved rejected released refused accepted declined withdrawn revoked superseded valid invalid confirmed cancelled "
    "freigegeben abgelehnt genehmigt zurückgewiesen zurückgezogen widerrufen gesperrt ersetzt gültig ungültig angenommen bestätigt storniert").split()}


def _same_content(mail: Mail, body, parsed: dict, known: dict) -> bool:
    """Is this the known mail again? Copies differ a little (a banner, another format, removed attachments); a mail with
    other words or with a file the known one does not have is another mail, even under the same Message-ID."""
    if known["fingerprint"] != _fingerprint(body.text):
        a, b = _bag(parsed["own"], parsed["segments"]), _bag(known["text"], known["quoted_parts"])
        most = max(sum(a.values()), sum(b.values()))
        if most and sum((a & b).values()) < 0.6 * most:
            return False
        if any(CODE.fullmatch(w) for w in a - b) and any(CODE.fullmatch(w) for w in b - a):
            return False                                # 'Rev B is approved' and 'Rev C is approved'
        other = (a - b) + (b - a)
        if sum(other.values()) <= 3 and other.keys() & _DECIDES:
            return False                                # '... is not approved', '... is rejected'
        if not most and notes.strip_prefixes(mail.subject) != notes.strip_prefixes(known["subject"]):
            return False
    for a in mail.attachments:
        if a.inline or a.kind != "file":
            continue
        # the .olm format stores rounded sizes; with the same name and size the content is not read again
        if any(h["name"] == a.name and abs(h["size"] - a.size) <= max(1, a.size / 10000) for h in known["attachments"]):
            continue
        if _load(a) is None and any(h["name"] == a.name for h in known["attachments"]):
            continue
        if not a.sha256 or a.sha256 not in {h["sha256"] for h in known["attachments"]}:
            return False
    return True


def link_lines(rec: dict, by_id: dict, history: dict, answers: dict) -> list:
    def to(uid):
        return notes.wikilink(by_id[uid]["slug"], by_id[uid]["subject"] or "(no subject)")
    lines, gap = [], " (nearest earlier mail; the one answered is not in the archive)" if rec["parent_missing"] else ""
    if rec["reply_to"]:
        lines.append(f"- **Reply to:** {to(rec['reply_to'])}{gap}")
    if rec["forward_of"]:
        lines.append(f"- **Forward of:** {to(rec['forward_of'])}{gap}")
    later = answers.get(rec["id"], [])
    if later:
        lines.append("- **Answered or forwarded in:** " + ", ".join(map(to, later[:20]))
                     + (f" and {len(later) - 20} more" if len(later) > 20 else ""))
    for q in rec["quotes"]:
        if q in history:
            h = history[q]
            who = " ".join(re.sub(r"[<>\[\]]", " ", h["from"]).split())
            lines.append(f"- **Quotes a mail that is not in the archive:** {', '.join(filter(None, [who, h['day']])) or 'sender unknown'}"
                         f" (`{q}` in `{library.LIBRARY}/history.jsonl`)")
    if rec["answers_in_quote"]:
        lines.append("- **Answers typed into the quoted text:**")
        lines += ["  - " + notes.defuse(line) for line in rec["answers_in_quote"]]
    if rec["hidden_text"]:
        lines.append(f"- **Check:** the mail holds {len(rec['hidden_text'])} characters of hidden text; they are only in the record")
    if lines:
        lines.append(f"- **Record:** `{rec['doc_id']}`, conversation `{rec['thread_id']}`")
    return [notes.defuse(line.replace("<!--", "<! --")) for line in lines]


def _existing_notes(out: Path) -> dict:
    """ID to note path, so that notes the user moved or renamed (but for the ID at the end) are found again."""
    found = {}
    for p in sorted((out / NOTES).rglob("*.md")):
        m = ID_AT_END.search(p.name)
        if m:
            found.setdefault(m.group(1), p)
    return found


class _Run:
    """One conversion. `fresh` holds the records made in this run, `recs` those of earlier runs."""

    def __init__(self, out: Path, opts: Options):
        self.out, self.opts = out, opts
        try:
            self.recs = library.read_jsonl(out / library.LIBRARY / "mails.jsonl")
            self.by_message = {}
            for r in self.recs:
                self.by_message.setdefault(r["key"].partition(OTHER)[0], []).append(r)
        except (ValueError, KeyError, TypeError):
            raise Refused(f"{library.LIBRARY}/mails.jsonl is damaged. Move that file away and run the command again: "
                          "existing notes are kept, and the library is built again from the archives you name") from None
        self.fresh, self.bodies = {}, {}
        self.counts, self.left_out, self.problems = Counter(), Counter(), []

    def problem(self, item, archive: str, reason: str, detail: str) -> None:
        self.problems.append((archive, item.folder, item.locator, reason, detail))

    def take(self, item, archive: str) -> None:
        reason = wanted_folder(item.folder, self.opts)
        if reason:
            self.left_out[reason] += 1
        elif isinstance(item, Skipped):
            if item.reason == "not_mail":
                self.left_out[item.detail or "not a mail"] += 1
            else:
                self.problem(item, archive, item.reason, item.detail)
        else:
            try:
                self._mail(item, archive)
            except Exception as exc:                    # one odd mail never stops the run
                self.problem(item, archive, "unreadable", type(exc).__name__)

    def _mail(self, mail: Mail, archive: str) -> None:
        opts = self.opts
        when = notes.local_time(notes.arrival(mail), opts.timezone)
        if (opts.since or opts.until) and (when is None or (opts.since and when.date() < opts.since) or (opts.until and when.date() > opts.until)):
            self.left_out["outside the dates" if when else "no date"] += 1
            return
        body = _text_of(mail)
        parsed, base = mail_parts.parse_body(body.text), notes.identity(mail, body.text)
        place, group = {"archive": archive, "folder": mail.folder}, self.by_message.setdefault(base, [])
        known = next((r for r in group if _same_content(mail, body, parsed, r)), None)
        if known is None and opts.overwrite:            # this version reads the text differently, but it is the mail from the same place
            known = next((r for r in group if r["key"] not in self.fresh and place in r["found_in"] and r["item"] == mail.locator), None)
        if known is not None and (known["key"] in self.fresh or not opts.overwrite):
            self.counts["duplicates" if known["key"] in self.fresh else "already_converted"] += 1
            if place not in known["found_in"]:
                known["found_in"].append(place)
            self._save_attachments(mail, archive, known)
            return
        for a in mail.attachments:
            self._save(a, _load(a), mail, archive)
        key = known["key"] if known else base
        if known is None and group:
            key = base + OTHER + hashlib.sha256("|".join([_fingerprint(body.text), *(a.sha256 or a.name for a in mail.attachments)])
                                                .encode("utf-8", "replace")).hexdigest()[:12]
            mail.warnings.append("same_id_other_content")
        rec = record(mail, key, body, parsed, archive, opts)
        if known is not None:
            rec.update(id=known["id"], slug=known["slug"], note=known["note"], category=opts.category or known["category"],
                       found_in=known["found_in"] + [p for p in rec["found_in"] if p not in known["found_in"]])
            group[group.index(known)] = rec
        else:
            group.append(rec)
        self.counts["hidden_text"] += bool(rec["hidden_text"])
        self.fresh[key], self.bodies[key] = rec, body.text
        self.problems += [row for row in _rows(rec)]

    def _save(self, a, data, mail, archive: str) -> None:
        if self.opts.attachments != "save" or self.opts.dry_run or a.inline or a.kind != "file" or not data:
            return
        target = self._target(a.sha256, a.name)
        try:
            if not _complete(target, len(data)):
                library.write_bytes(target, data)
                self.counts["attachments_saved"] += 1
        except OSError as exc:
            self.problem(mail, archive, "not_saved", f"{a.name}: {exc.strerror or type(exc).__name__}")

    def _target(self, sha: str, name: str) -> Path:
        return self.out / ATTACHMENTS / (sha + safe_extension(name))

    def _save_attachments(self, mail: Mail, archive: str, known: dict) -> None:
        """Attachments of a mail that was converted before without --attachments save, or whose saving failed."""
        if self.opts.attachments != "save" or self.opts.dry_run:
            return
        wanted = [h for h in known["attachments"] if not h["inline"] and h["kind"] == "file" and (h["size"] or not h["sha256"])]
        if all(h["sha256"] and _complete(self._target(h["sha256"], h["name"]), h["size"]) for h in wanted):
            return
        for a in mail.attachments:
            if a.kind == "file" and not a.inline:
                self._save(a, _load(a), mail, archive)
                row = next((h for h in wanted if h["name"] == a.name and not h["sha256"]), None)
                if row is not None and a.sha256:
                    row.update(size=a.size, sha256=a.sha256)
                    row.pop("problem", None)


def _complete(path: Path, size: int) -> bool:
    try:
        return path.stat().st_size == size
    except OSError:
        return False


def _rows(rec: dict) -> list:
    """What problems.csv says about a converted mail."""
    place = rec["found_in"][0]
    where = (place["archive"], place["folder"], rec["item"])
    return [(*where, "attachment", f"{a['name']}: {a['problem']}") for a in rec["attachments"] if a.get("problem")] + \
           [(*where, "warning", w) for w in rec["warnings"] if w not in QUIET_WARNINGS]


def _earlier_problems(out: Path, complete: set, opts: Options) -> list:
    """Rows of earlier runs about items that this run did not look at again. Rows about converted mails come from the records."""
    try:
        with (out / library.LIBRARY / PROBLEMS).open(encoding="utf-8", newline="") as fh:
            rows = [tuple(r) for r in csv.reader(fh)][1:]
    except (OSError, ValueError, csv.Error):
        return []

    def looked_at(r):
        if r[3] in ("attachment", "warning") or not r[0]:
            return True
        if r[3] == "not_saved" and opts.attachments != "save":
            return False
        return r[0] in complete and not wanted_folder(r[1].lstrip("'"), opts)
    return [r for r in rows if len(r) == 5 and not looked_at(r)]


def convert(inputs: list, out: Path, opts: Options, log=lambda text: print(text, file=sys.stderr)) -> dict:
    check_output(out)
    if opts.hub_dir is not None:
        check_output(opts.hub_dir)
        check_hub(out, opts.hub_dir)
    opts.category = safe_folder_name(opts.category) if opts.category else ""
    run = _Run(out, opts)
    counts, failed_inputs, complete = run.counts, [], set()
    for path in inputs:
        try:
            kind = readers.detect(path)
            log(f"Reading {path.name} ({kind})")
            for item in readers.read(path, kind):
                counts["items"] += 1
                if counts["items"] % 1000 == 0:
                    log(f"  {counts['items']} items")
                run.take(item, path.name)
            complete.add(path.name)
        except ArchiveError as exc:
            failed_inputs.append((path.name, str(exc)))
        except OSError as exc:
            failed_inputs.append((path.name, f"cannot be read ({exc.strerror or type(exc).__name__})"))
        except Exception as exc:
            failed_inputs.append((path.name, f"reading stopped ({type(exc).__name__}); the mails before that were converted"))
        if failed_inputs and failed_inputs[-1][0] == path.name and path.name not in complete:
            log(f"  {path.name}: {failed_inputs[-1][1]}")

    fresh, taken = run.fresh, {r["id"]: r["key"] for r in run.recs}
    present = _existing_notes(out)
    for rec in sorted((r for r in fresh.values() if not r["id"]), key=lambda r: (*threads.sort_key(r), r["key"])):
        rec["id"] = notes.assign_id(rec["key"], taken)
        when = notes.datetime.fromisoformat(rec["date_local"]) if rec["date_local"] else None
        rec["slug"] = notes.file_stem(when, rec["subject"], rec["id"])
        rec["note"] = f"{NOTES}/{when:%Y}/{rec['slug']}.md" if when else f"{NOTES}/undated/{rec['slug']}.md"
        counts["new"] += 1
        if rec["id"] in present and not opts.category:  # a note of the macro, or of a library that was lost
            rec["category"] = _category_of(present[rec["id"]])
    counts["updated"] = len(fresh) - counts["new"]
    recs = [r for r in run.recs if r["key"] not in fresh] + list(fresh.values())
    log(f"Linking {len(recs)} mails")
    history, link_stats = threads.link(recs)
    report = {"version": __version__, "dry_run": opts.dry_run}
    if not opts.dry_run and (recs or run.problems):
        _write_notes(run, recs, history, present)
        report["library"] = library.write(out, recs, history)
    report.update(counts=dict(counts), left_out=dict(run.left_out), problems=dict(Counter(p[3] for p in run.problems)),
                  inputs_failed=[{"input": n, "reason": r} for n, r in failed_inputs], links=link_stats)
    if not opts.dry_run and (recs or run.problems):
        library.write_if_changed(out / library.LIBRARY / REPORT, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        rows = [tuple(library._cell(str(c)) for c in row) for row in
                [*(row for r in recs for row in _rows(r)), *(p for p in run.problems if p[3] not in ("attachment", "warning"))]]
        rows = list(dict.fromkeys([*rows, *_earlier_problems(out, complete, opts)]))
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows([("archive", "folder", "item", "reason", "detail"), *rows])
        library.write_if_changed(out / library.LIBRARY / PROBLEMS, buf.getvalue())
    report["recs"] = recs
    return report


def _category_of(path: Path) -> str:
    try:
        found = notes.header_text_value(_read_note(path)[0], "category")
    except (OSError, UnicodeDecodeError):
        found = ""
    return found if found and safe_folder_name(found) == found else DEFAULT_CATEGORY


def _read_note(path: Path) -> tuple:
    """(text with LF line ends, function that gives it back the line ends and byte order mark it had)."""
    text = path.read_bytes().decode("utf-8")
    mark = "\ufeff" if text.startswith("\ufeff") else ""
    text = text[len(mark):]
    windows = "\r\n" in text and text.count("\r\n") == text.count("\n")
    return (text.replace("\r\n", "\n") if windows else text), lambda t: mark + (t.replace("\n", "\r\n") if windows else t)


def _write_notes(run: _Run, recs: list, history: list, present: dict) -> None:
    out, opts, counts = run.out, run.opts, run.counts
    counts.update(notes_written=0, hub_copies=0)
    by_id, lost = {r["id"]: r for r in recs}, {h["id"]: h for h in history}
    for r in recs:                                      # first, because links use the current file names
        path = present.get(r["id"])
        if path is not None:
            r["slug"], r["note"] = path.stem, path.relative_to(out).as_posix()
    answers = {}
    for r in recs:
        parent = r["reply_to"] or r["forward_of"]
        if parent:
            answers.setdefault(parent, []).append(r["id"])
    copied = {m.group(1) for p in opts.hub_dir.glob("*.md") for m in [ID_AT_END.search(p.name)] if m} if opts.hub_dir is not None else set()
    for r in recs:
        path, text, restore = present.get(r["id"]), None, lambda t: t
        try:
            if path is not None:
                text, restore = _read_note(path)
            own = {}
            if text is not None and r["key"] in run.fresh:
                if not opts.overwrite:
                    counts["notes_kept"] += 1
                else:
                    own = notes.user_fields(text)
                    if own is None:
                        run.problems.append(("", "", r["note"], "note_left_alone", "its header cannot be read; not written again"))
            if text is None or (r["key"] in run.fresh and opts.overwrite and own is not None):
                new = notes.render(r, content(r, run.bodies.get(r["key"])), own)
            else:
                new = text
            new = notes.with_links(new, link_lines(r, by_id, lost, answers))
            if new != text:
                library.write_if_changed(path or out / r["note"], restore(new))
                counts["notes_written"] += 1
            if opts.hub_dir is not None and r["containers"] and r["id"] not in copied:
                counts["hub_copies"] += library.write_if_changed(opts.hub_dir / f"{r['slug']}.md", notes.without_links(new))
        except UnicodeDecodeError:
            run.problems.append(("", "", r["note"], "note_left_alone", "it is not stored as UTF-8"))
        except OSError as exc:                          # a locked file or folder: the others are still written
            run.problems.append(("", "", r["note"], "not_written", exc.strerror or type(exc).__name__))
