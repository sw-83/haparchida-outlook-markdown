# SPDX-License-Identifier: MIT
"""The folder layer `_library/`: records, conversations, chunks and link tables for search, RAG and graphs.

  mails.jsonl     one record per mail, the complete data (schema outlook_markdown.mail/1)
  threads.jsonl   one line per conversation
  history.jsonl   earlier mails that exist only as quoted text
  chunks.jsonl    the senders' own words in search-sized pieces (schema outlook_markdown.chunk/1)
  catalog.jsonl   one short line per mail
  nodes.csv       mails, conversations, attachments, CDE containers, quoted mails
  edges.csv       source, target, type, reason
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
from collections import defaultdict
from pathlib import Path

from .notes import thread_name
from .threads import sort_key

LIBRARY = "_library"
MAIL_SCHEMA, CHUNK_SCHEMA = "outlook_markdown.mail/1", "outlook_markdown.chunk/1"
THREAD_SCHEMA, HISTORY_SCHEMA = "outlook_markdown.thread/1", "outlook_markdown.history/1"
CHUNK_CHARS = 1200
ISO_ID = re.compile(r"(?<![A-Z0-9-])([A-Z0-9]+(?:-[A-Z0-9]+){6})(?![A-Z0-9-])")       # ISO 19650 name with seven fields


def write_bytes(path: Path, data: bytes) -> None:
    """Writes through a temporary file, so an interrupted run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name[:40] + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def write_if_changed(path: Path, text: str) -> bool:
    data = text.encode("utf-8", "replace")
    try:
        if path.read_bytes() == data:
            return False
    except OSError:
        pass
    write_bytes(path, data)
    return True


def jsonl(rows) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def read_jsonl(path: Path) -> list:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def rows(path: Path) -> tuple:
    """(the objects of a .jsonl file, number of lines that cannot be read): for files that can be made again."""
    out, bad = [], 0
    for line in path.read_bytes().decode("utf-8", "replace").split("\n") if path.is_file() else ():
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            row = None
        if isinstance(row, dict):
            out.append(row)
        else:
            bad += bool(line.strip())
    return out, bad


def containers(subject: str, attachments: list) -> list:
    """ISO 19650 container IDs named in the subject or in an attachment name, with where they were found."""
    found = {}
    for a in attachments:
        for m in ISO_ID.finditer(re.sub(r"\.[A-Za-z0-9]{1,6}$", "", a["name"]).upper()):
            found.setdefault(m.group(1), "attachment name")
    for m in ISO_ID.finditer(subject.upper()):
        found.setdefault(m.group(1), "subject")
    return [{"id": k, "found_in": v} for k, v in found.items()]


def split_text(text: str) -> list:
    """Pieces of about CHUNK_CHARS, cut between paragraphs, else lines, else sentences, else anywhere."""
    def cut(block, seps):
        if len(block) <= CHUNK_CHARS:
            return [block]
        if not seps:
            return [block[i:i + CHUNK_CHARS] for i in range(0, len(block), CHUNK_CHARS)]
        sep, glue = seps[0]
        out, current = [], ""
        for part in re.split(sep, block):
            if current and len(current) + len(glue) + len(part) > CHUNK_CHARS:
                out.append(current)
                current = part
            else:
                current = f"{current}{glue}{part}" if current else part
        return [piece for c in [*out, current] for piece in cut(c, seps[1:])]
    return [p.strip() for p in cut(text.strip(), [(r"\n{2,}", "\n\n"), (r"\n", "\n"), (r"(?<=[.!?;:])\s+", " "), (r"\s+", " ")]) if p.strip()]


def chunks(recs: list, history: list) -> list:
    out, by_id = [], {r["id"]: r for r in recs}

    def add(kind, r, text, prefix, **flags):
        for n, piece in enumerate(split_text(text), 1):
            out.append({"schema": CHUNK_SCHEMA, "id": f"{prefix}-{n}", "doc_id": r["doc_id"], "slug": r["slug"], "kind": kind,
                        "section": [r["subject"] or "(no subject)"], "text": piece, "anchor": f"{r['slug']}#Content",
                        "items": [a["sha256"][:12] for a in r["attachments"] if a["sha256"] and not a["inline"]] if kind == "text" else [],
                        "thread_id": r["thread_id"], "date": r["date_local"][:10],
                        "flags": {"role": r["role"], "hidden_text": bool(r["hidden_text"]), **flags}})
    for r in recs:
        add("text", r, r["main_text"], r["doc_id"], body_source=r["body_source"])
    for h in history:
        r = by_id[h["seen_in"][0]]
        add("quoted", r, h["text"], f"{r['doc_id']}-{h['id']}", quoted_id=h["id"], quoted_date=h["day"])
    return out


def threads(recs: list) -> list:
    groups = defaultdict(list)
    for r in sorted(recs, key=sort_key):
        groups[r["thread_id"]].append(r)
    rows = []
    for tid, members in groups.items():
        seen = {}
        for r in members:
            for p in [r["from"], *r["to"], *r["cc"]]:
                label = p["name"] or p["email"]
                if label:
                    seen.setdefault((p["email"] or p["name"]).casefold(), label)
        dates = [r["date_local"] for r in members if r["date_local"]]
        rows.append({"schema": THREAD_SCHEMA, "id": tid, "topic": thread_name(members[0]["topic"], members[0]["subject"]),
                     "first": min(dates, default=""), "last": max(dates, default=""), "mails": [r["id"] for r in members],
                     "slugs": [r["slug"] for r in members], "people": list(seen.values()),
                     "containers": sorted({c["id"] for r in members for c in r["containers"]})})
    return sorted(rows, key=lambda t: (t["first"], t["id"]))


def graph(recs: list, thread_rows: list, history: list) -> tuple:
    """(nodes, edges) as rows. An attachment's doc_id is the one haparchida-pdf-markdown gives the same file."""
    slug = {r["id"]: r["slug"] for r in recs}
    nodes, edges = {}, {}

    def node(nid, kind, label, doc="", year="", note=""):
        nodes.setdefault(nid, (nid, kind, _cell(" ".join(label.split())), doc, year, note))

    def edge(a, b, kind, reason):
        edges.setdefault((a, b, kind), (a, b, kind, _cell(reason)))
    for r in recs:
        node(r["slug"], "mail", r["subject"] or "(no subject)", r["doc_id"], r["date_local"][:4], r["note"])
    for t in thread_rows:
        node("thread:" + t["id"], "thread", t["topic"], "", t["first"][:4])
    for h in history:
        node("quoted:" + h["id"], "quoted_mail", h["subject"] or h["from"] or h["id"], "", h["day"][:4])
    for r in recs:
        edge(r["slug"], "thread:" + r["thread_id"], "in_thread", "same conversation")
        for field, kind in (("reply_to", "reply_to"), ("forward_of", "forward_of")):
            if r[field]:
                edge(r["slug"], slug[r[field]], kind, r["link_source"] + (", nearest earlier mail" if r["parent_missing"] else ""))
        for q in r["quotes"]:
            if q in slug:
                edge(r["slug"], slug[q], "quotes", "quoted text")
            else:
                edge(r["slug"], "quoted:" + q, "quotes", "quoted text, mail not in the archive")
        if r["same_text_as"]:
            edge(r["slug"], slug[r["same_text_as"]], "same_text", "same text, other message id")
        for a in r["attachments"]:
            if not a["inline"]:
                nid = "attachment:" + (a["sha256"][:12] or f"{r['doc_id']}/{a['name']}")
                node(nid, "attachment", a["name"], a["sha256"][:12])
                edge(r["slug"], nid, "has_attachment", a["name"])
        for c in r["containers"]:
            node("container:" + c["id"], "container", c["id"])
            edge(r["slug"], "container:" + c["id"], "names_container", c["found_in"])
    return list(nodes.values()), list(edges.values())


def _cell(text: str) -> str:
    """Subjects and file names come from strangers: a spreadsheet must not run them as a formula."""
    text = re.sub("[\x00-\x08\x0e-\x1b]", "", text)           # older Python versions cannot write these to a table
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t") else text


def _csv(header, rows) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows([re.sub("[\x00-\x08\x0e-\x1b]", "", c) if isinstance(c, str) else c for c in row] for row in rows)
    return buf.getvalue()


def catalog_line(r: dict) -> dict:
    return {"slug": r["slug"], "doc_id": r["doc_id"], "id": r["id"], "title": r["subject"], "date": r["date_local"][:10],
            "from": r["from"]["name"] or r["from"]["email"], "thread_id": r["thread_id"], "role": r["role"], "note": r["note"],
            "attachments": sum(not a["inline"] for a in r["attachments"]), "containers": [c["id"] for c in r["containers"]]}


def write(out: Path, recs: list, history: list) -> dict:
    lib = out / LIBRARY
    rows = threads(recs)
    nodes, edges = graph(recs, rows, history)
    pieces = chunks(recs, history)
    write_if_changed(lib / "threads.jsonl", jsonl(rows))
    write_if_changed(lib / "history.jsonl", jsonl({"schema": HISTORY_SCHEMA, **h} for h in history))
    write_if_changed(lib / "chunks.jsonl", jsonl(pieces))
    write_if_changed(lib / "catalog.jsonl", jsonl(map(catalog_line, recs)))
    write_if_changed(lib / "nodes.csv", _csv(("id", "kind", "label", "doc_id", "year", "note"), nodes))
    write_if_changed(lib / "edges.csv", _csv(("source", "target", "type", "reason"), edges))
    write_if_changed(lib / "mails.jsonl", jsonl(recs))              # last: the record that a run was completed
    return {"mails": len(recs), "threads": len(rows), "quoted_mails": len(history), "chunks": len(pieces), "nodes": len(nodes),
            "edges": len(edges)}
