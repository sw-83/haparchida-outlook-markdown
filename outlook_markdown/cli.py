# SPDX-License-Identifier: MIT
"""Command line: inspect, convert, brief, audit."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__, notes, readers
from .converter import Options, Refused, convert
from .model import ArchiveError, Mail
from .safety import STANDARD_FOLDERS, is_discard_folder


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("use the form YYYY-MM-DD") from None


def _zone(text: str) -> str:
    try:
        ZoneInfo(text)
        return text
    except Exception:
        raise argparse.ArgumentTypeError("unknown time zone; use a name such as Europe/Berlin (on Windows: pip install tzdata)") from None


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="outlook_markdown", description="Outlook archives and mail files to Markdown notes, locally and read-only.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    kinds = ".pst, .ost, .olm, .eml, .mbox file or a folder of .eml files"

    i = sub.add_parser("inspect", help="count what an archive holds, without showing subjects, names or text")
    i.add_argument("archive", type=Path, nargs="+", help=kinds)
    i.add_argument("--show-folders", action="store_true", help="show the names of your own folders too (default: 'own folder 1' ...)")

    c = sub.add_parser("convert", help="write one Markdown note per mail, and the library for search and analysis")
    c.add_argument("archive", type=Path, nargs="+", help=kinds)
    c.add_argument("-o", "--output", type=Path, required=True, metavar="DIR", help="output folder (refused inside a git repository)")
    c.add_argument("--folder", action="append", default=[], metavar="NAME", help="only this mail folder and what is below it; may be repeated")
    c.add_argument("--include-discarded", action="store_true", help="also read Deleted Items, Junk, Drafts and Outbox")
    c.add_argument("--since", type=_date, metavar="YYYY-MM-DD", help="only mails from this day on")
    c.add_argument("--until", type=_date, metavar="YYYY-MM-DD", help="only mails up to and including this day")
    c.add_argument("--category", default="", help="category field and tag of the notes written in this run (default: uncategorized)")
    c.add_argument("--timezone", type=_zone, metavar="NAME", help="time zone of dates and file names (default: this computer's)")
    c.add_argument("--attachments", choices=("none", "save"), default="none", help="save: copy attachments to attachments/<sha256>.<ext>")
    c.add_argument("--full-body", action="store_true", help="keep the quoted earlier mails in the notes")
    c.add_argument("--overwrite", action="store_true", help="write existing notes again; the header fields you filled in or added are kept")
    c.add_argument("--dry-run", action="store_true", help="read and count, write nothing")
    c.add_argument("--hub-dir", type=Path, metavar="DIR", help="also copy the notes that name an ISO 19650 container into this folder "
                   "(<project>/raw/mail of haparchida-aec-orchestrator)")

    b = sub.add_parser("brief", help="read what the converted mails say about which drawing, with dates: information for people, no decisions")
    b.add_argument("folder", type=Path, help="output folder of convert")
    b.add_argument("--init", action="store_true", help="write a first _briefs/settings.json (drawing IDs, status words, mail domains) and stop")
    b.add_argument("--context", type=Path, metavar="FILE", help="registry of haparchida-aec-orchestrator "
                   "(<project>/_orchestrator/registry.json): its drawing IDs, titles and file names help to find the drawing")
    b.add_argument("--llm", choices=("lmstudio", "ollama", "openai"), default="", help="let a language model on this computer read what the fixed rules "
                   "leave open (openai: any local server with this interface); off by default")
    b.add_argument("--llm-url", default="", metavar="URL", help="address of the local server; other computers are refused")
    b.add_argument("--model", default="", metavar="NAME", help="name of the local model (default: the only one the server offers)")
    b.add_argument("--all", action="store_true", help="the model reads every mail, not only conversations about drawings")
    b.add_argument("--since", type=_date, metavar="YYYY-MM-DD", help="the model reads only mails from this day on")
    b.add_argument("--hub-dir", type=Path, metavar="DIR", help="also write mail_context.jsonl, without names and mail text, into this folder "
                   "(<project>/raw/mail of haparchida-aec-orchestrator); needs --context")

    a = sub.add_parser("audit", help="check an output folder; changes nothing")
    a.add_argument("folder", type=Path)
    return p


def _inspect(args) -> int:
    failed = 0
    for n, path in enumerate(args.archive, 1):
        folders, skipped, bodies = {}, Counter(), Counter()
        dates, no_id = [], 0
        try:
            kind = readers.detect(path)
            for item in readers.read(path, kind):
                row = folders.setdefault(item.folder, Counter())
                if isinstance(item, Mail):
                    row["mails"] += 1
                    no_id += not item.message_id
                    when = notes.arrival(item)
                    if when:
                        dates.append(when)
                    bodies["HTML" if item.html else "plain text" if item.plain else "RTF" if item.rtf else "empty"] += 1
                    row["attachments"] += sum(not a.inline for a in item.attachments)
                else:
                    row["other"] += 1
                    skipped[(item.reason, item.detail)] += 1
        except (ArchiveError, OSError) as exc:
            reason = str(exc) if isinstance(exc, ArchiveError) else f"cannot be read ({type(exc).__name__})"
            print(f"Archive {n}: {reason}")
            failed += 1
            continue
        mails = sum(f["mails"] for f in folders.values())
        print(f"Archive {n}: format {kind}, {mails} mails, {sum(f['attachments'] for f in folders.values())} attachments")
        if dates:
            print(f"  from {min(dates):%Y-%m-%d} to {max(dates):%Y-%m-%d} (UTC)")
        print(f"  without Message-ID: {no_id}; text stored as: " + (", ".join(f"{k} {v}" for k, v in bodies.most_common()) or "-"))
        own = {}                                        # the same folder keeps its number
        for name, f in folders.items():
            parts = []
            for part in name.split("/") if name else ["(top)"]:
                if args.show_folders or part.casefold() in STANDARD_FOLDERS or part == "(top)":
                    parts.append(part)
                else:
                    parts.append(f"own folder {own.setdefault(part, len(own) + 1)}")
            note = "  [left out unless --include-discarded]" if is_discard_folder(name) else ""
            print(f"  {' / '.join(parts)}: {f['mails']} mails, {f['attachments']} attachments, {f['other']} other items{note}")
        for (reason, detail), count in skipped.most_common():
            print(f"  not converted: {count} x {reason.replace('_', ' ')}" + (f" ({detail})" if detail else ""))
    return 1 if failed else 0


def _convert(args) -> int:
    opts = Options(args.folder, args.include_discarded, args.since, args.until, args.category, args.timezone or "", args.attachments,
                   args.full_body, args.overwrite, args.dry_run, args.hub_dir)
    try:
        r = convert(args.archive, args.output, opts)
    except Refused as exc:
        print(f"Refused: {exc}.", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"The output cannot be written ({exc.strerror or type(exc).__name__}). Fix the cause and run the same command again; "
              "your notes are kept.", file=sys.stderr)
        return 1
    c = r["counts"]
    print(("Dry run, nothing written. " if args.dry_run else "") + f"{c.get('new', 0)} new mails, {c.get('updated', 0)} written again, "
          f"{c.get('already_converted', 0)} already there, {c.get('duplicates', 0)} duplicates.")
    if "library" in r:
        lib = r["library"]
        print(f"Library: {lib['mails']} mails in {lib['threads']} conversations, {lib['quoted_mails']} earlier mails known only from quotes, "
              f"{lib['chunks']} chunks, {lib['edges']} links.")
    if args.hub_dir and not args.dry_run:
        print(f"Copied to the hub folder: {c.get('hub_copies', 0)} notes that name a container.")
    for reason, count in sorted(r["left_out"].items()):
        print(f"Left out: {count} x {reason}")
    if c.get("notes_kept"):
        print(f"Kept: {c['notes_kept']} notes that were there already; only their links were updated.")
    if args.attachments == "save" and not args.dry_run:
        print(f"Attachments saved: {c.get('attachments_saved', 0)} new files.")
    if c.get("hidden_text"):
        print(f"Hidden text: {c['hidden_text']} mails (kept out of the notes, see hidden_text in mails.jsonl)")
    for reason, count in sorted(r["problems"].items()):
        print(f"Problem: {count} x {reason.replace('_', ' ')}" + ("" if args.dry_run else " (see _library/problems.csv)"))
    for f in r["inputs_failed"]:
        print(f"Not read: {f['input']}: {f['reason']}", file=sys.stderr)
    return 1 if r["inputs_failed"] or any(k != "warning" for k in r["problems"]) else 0


def _brief(args) -> int:
    from . import briefs
    from .local_llm import ModelError
    from .settings import SettingsError
    try:
        r = briefs.run(args.folder, args.context, args.hub_dir, args.init, args.llm, args.llm_url, args.model, args.all,
                       args.since.isoformat() if args.since else "", lambda text: print(text, file=sys.stderr))
    except (Refused, SettingsError, ModelError) as exc:
        print(f"Refused: {exc}.", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"The briefs cannot be written ({exc.strerror or type(exc).__name__}). Fix the cause and run the same command again.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"A file of the library or of _briefs is damaged ({type(exc).__name__}); run audit.", file=sys.stderr)
        return 1
    if "init" in r:
        print("\n".join(r["init"]))
        return 0
    print(f"{r['mails']} mails read: {r['briefs']} name a drawing, {r['statements']} statements about {r['drawings']} drawings.")
    if r["llm"]:
        c = r["llm"]
        print(f"Local model: {c['read']} mails read now, {c['kept']} from earlier runs, {c['failed']} failed, "
              f"{c['wanted'] - c['read'] - c['kept'] - c['failed']} left; {r['ai_statements']} of the statements are its readings.")
    if r["odd"]:
        print(f"Not read: {len(r['odd'])} mail(s) with text this version cannot handle, e.g. id {r['odd'][0]}.")
    if r["pages_kept"]:
        print(f"Kept: {r['pages_kept']} page(s) you wrote or changed; the new page stands beside it with a number at the end of its name.")
    if "hub" in r:
        print(f"For the hub: {r['hub']} statements in {briefs.CONTEXT_FILE}"
              + (f", {r['hub_left']} left out (drawing not in the registry, or not a usable value)." if r["hub_left"] else "."))
    if r.get("hub_other"):
        print("Roles the hub does not know, shown there as \"other\": " + ", ".join(r["hub_other"]) + " (list in docs/reference.md).")
    if r["roles_missing"]:
        print("No roles yet: run brief --init, then give the mail domains a role in _briefs/settings.json.")
    return 0


def _audit(args) -> int:
    from .audit import audit
    if not args.folder.is_dir():
        print("The folder does not exist.", file=sys.stderr)
        return 1
    found = audit(args.folder)
    for line in found:
        print(line)
    print(f"{len(found)} problem(s)." if found else "No problems found.")
    return 1 if found else 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")        # a Windows console may not know every character
    args = parser().parse_args(argv)
    return {"inspect": _inspect, "convert": _convert, "brief": _brief, "audit": _audit}[args.command](args)
