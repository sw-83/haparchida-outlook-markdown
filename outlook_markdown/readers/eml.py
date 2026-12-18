# SPDX-License-Identifier: MIT
"""Single mails (.eml), folders of them, and mailboxes (.mbox). Standard library only."""
from __future__ import annotations

import base64
import binascii
import re
from email import message_from_bytes, policy
from email.message import Message
from pathlib import Path
from typing import Iterator

from ..model import ArchiveError, Attachment, Mail, Skipped
from ..safety import MAX_ATTACHMENT_BYTES, MAX_ITEM_BYTES
from .common import decode_text, header_text, is_inline, message_id, message_ids, parse_date, people

MAX_MESSAGE = MAX_ITEM_BYTES + MAX_ATTACHMENT_BYTES
MAX_PARTS = 2000
HEADER_LINE = re.compile(rb"[!-9;-~]{1,80}:|>From ")
MBOX_LINE = re.compile(rb"From (?:.*\b\d{1,2}:\d\d\b|\s*(?:-|\S+@\S*)?\s*$)")        # with a time, or with nothing but an address


def read_file(path: Path, folder: str = "", locator: str = "") -> Iterator:
    size = path.stat().st_size
    if size > MAX_MESSAGE:
        yield Skipped(folder, "too_large", f"{size} bytes", locator or path.name)
        return
    yield parse(path.read_bytes(), folder, locator or path.name)


def read_folder(root: Path) -> Iterator:
    files = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".eml", ".emlx", ".msg") and p.is_file())
    if not files:
        raise ArchiveError("the folder holds no .eml files")
    for path in files:
        rel = path.relative_to(root)
        folder = "/".join(rel.parts[:-1]) or root.name
        if path.suffix.lower() != ".eml" or path.is_symlink():
            yield Skipped(folder, "unsupported_format", "link to another file" if path.is_symlink() else path.suffix.lower(), rel.as_posix())
            continue
        try:
            yield from read_file(path, folder, rel.as_posix())
        except OSError as exc:
            yield Skipped(folder, "unreadable", type(exc).__name__, rel.as_posix())


def read_mbox(path: Path, folder: str = "") -> Iterator:
    """Splits at 'From ' lines that follow an empty line and stand before a mail header, so that a sentence such as
    'From tomorrow on ...' stays text. Streaming: the size of the file does not matter."""
    lines, size, n, blank, started, too_large = [], 0, 0, True, False, False

    def finish():
        where = f"message {n}"
        if too_large:
            return Skipped(folder, "too_large", f"{size} bytes", where)
        return parse(b"".join(lines), folder, where)

    with path.open("rb") as fh:
        following = fh.readline(1 << 20)
        while following:
            line, following = following, fh.readline(1 << 20)
            if blank and line.startswith(b"From ") and (not started or (MBOX_LINE.match(line) and (HEADER_LINE.match(following) or not following.strip()))):
                if started:
                    yield finish()
                lines, size, too_large, started = [], 0, False, True
                n += 1
                blank = False
                continue
            blank = line in (b"\n", b"\r\n")
            if not started:
                if blank:
                    continue
                raise ArchiveError("not an mbox file (it does not start with a 'From ' line)")
            size += len(line)
            if size > MAX_MESSAGE:
                too_large, lines = True, []
                continue
            bare = line.lstrip(b">")
            lines.append(line[1:] if line[:1] == b">" and bare.startswith(b"From ") else line)
    if started:
        yield finish()


def parse(raw: bytes, folder: str = "", locator: str = ""):
    """Mail or Skipped."""
    try:
        msg = message_from_bytes(raw, policy=policy.compat32)
        _repair(msg)
        return _mail(msg, folder, locator)
    except Exception as exc:                            # one broken mail never stops the run
        return Skipped(folder, "unreadable", type(exc).__name__, locator)


def _repair(part: Message) -> None:
    """Headers with raw 8-bit characters instead of encoded words: UTF-8, else Windows-1252."""
    items = [(name, str(value)) for name, value in part.raw_items()]
    if not any("\udc80" <= c <= "\udcff" for _name, value in items for c in value):
        return
    for name in {name for name, _value in items}:
        del part[name]
    for name, value in items:
        part[name] = decode_text(value.encode("utf-8", "surrogateescape"))


def _payload(part: Message) -> bytes:
    data = part.get_payload(decode=True)
    return data if isinstance(data, bytes) else b""


def _text(part: Message) -> str:
    return decode_text(_payload(part), part.get_content_charset() or "")


def _mail(msg: Message, folder: str, locator: str):
    kind = msg.get_content_type()
    if not any(msg.get(h) for h in ("From", "Date", "Subject", "Message-ID", "To")):
        return Skipped(folder, "unreadable", "no mail headers", locator)
    if kind == "multipart/report":
        return Skipped(folder, "not_mail", "delivery or read report", locator)
    if kind in ("application/pkcs7-mime", "application/x-pkcs7-mime", "multipart/encrypted"):
        if "signed" not in str(msg.get_param("smime-type") or ""):
            return Skipped(folder, "encrypted", "S/MIME or PGP", locator)
        return Skipped(folder, "unreadable", "opaque signed mail", locator)
    sender = people(msg.get_all("From", [])) or people(msg.get_all("Sender", []))
    mail = Mail(
        subject=header_text(msg.get("Subject")), to=people(msg.get_all("To", [])), cc=people(msg.get_all("Cc", [])),
        bcc=people(msg.get_all("Bcc", [])), message_id=message_id(str(msg.get("Message-ID") or "")),
        in_reply_to=next(iter(message_ids(str(msg.get("In-Reply-To") or ""))), ""),
        references=message_ids(str(msg.get("References") or "")), topic=header_text(msg.get("Thread-Topic")),
        sent=parse_date(msg.get("Date")), folder=folder, locator=locator,
        categories=[c.strip() for c in header_text(msg.get("Keywords")).split(",") if c.strip()],
        importance={"high": "high", "low": "low"}.get(str(msg.get("Importance") or "").strip().lower(), "normal"))
    if sender:
        mail.sender = sender[0]
    first_hop = next(iter(msg.get_all("Received", [])), "")
    mail.received = parse_date(str(first_hop).rpartition(";")[2]) if ";" in str(first_hop) else None
    try:
        mail.conversation_index = base64.b64decode("".join(str(msg.get("Thread-Index") or "").split()), validate=True).hex()
    except (binascii.Error, ValueError):
        pass
    texts = [(p, h) for p, h in _collect(msg, mail, [0]) if p.strip() or h.strip()]
    mail.plain = "\n\n".join(p for p, _h in texts if p.strip())
    mail.html = "\n".join(h for _p, h in texts if h.strip())
    if len(texts) > 1 and mail.html:
        mail.texts = texts
    return mail


def _alternative(branches: list) -> list:
    """One text in several forms: the plain form beside the formatted one."""
    plain = "\n\n".join(p for texts in branches for p, h in texts if p.strip() and not h.strip())
    formatted = [texts for texts in branches if any(h.strip() for _p, h in texts)]
    if not formatted:
        return [(next((p for texts in branches for p, _h in texts if p.strip()), ""), "")]
    return [(plain or "\n\n".join(p for p, _h in formatted[-1] if p.strip()), "\n".join(h for _p, h in formatted[-1] if h.strip()))]


def _attached_mail(inner: Message) -> tuple:
    """(bytes, problem) of an attached mail. A damaged one must not take the mail around it with it."""
    try:
        return inner.as_bytes(), ""
    except Exception:
        try:
            return inner.as_string().encode("utf-8", "surrogateescape"), ""
        except Exception:
            return b"", "unreadable"


def _collect(part: Message, mail: Mail, count: list) -> list:
    """The texts of the mail in order, as (plain, html); attachments go to the mail."""
    count[0] += 1
    if count[0] > MAX_PARTS:
        if "too_many_parts" not in mail.warnings:
            mail.warnings.append("too_many_parts")
        return []
    _repair(part)
    kind, disposition = part.get_content_type(), part.get_content_disposition() or ""
    name = header_text(part.get_filename() or "")
    if kind == "message/rfc822":
        inner = part.get_payload()
        inner = inner[0] if isinstance(inner, list) and inner else None
        data, problem = _attached_mail(inner) if inner is not None else (b"", "")
        if inner is not None:
            _repair(inner)
        title = name or (header_text(inner.get("Subject")) if inner is not None else "") or "attached mail"
        mail.attachments.append(Attachment(title, len(data), kind, "embedded_mail", load=lambda d=data: d, problem=problem))
        return []
    if part.is_multipart():
        branches = [_collect(sub, mail, count) for sub in part.get_payload()]
        return _alternative(branches) if kind == "multipart/alternative" else [t for texts in branches for t in texts]
    if kind in ("text/plain", "text/html") and disposition != "attachment" and not name:
        return [(_text(part), "") if kind == "text/plain" else ("", _text(part))]
    data = _payload(part)
    if kind in ("application/pkcs7-signature", "application/x-pkcs7-signature", "application/pgp-signature"):
        return []
    name = name or f"attachment {len(mail.attachments) + 1}"
    cid = str(part.get("Content-ID") or "")
    mail.attachments.append(Attachment(name, len(data), kind, "file", is_inline(name, len(data), cid if disposition != "attachment" else ""),
                                       load=lambda d=data: d))
    return []
