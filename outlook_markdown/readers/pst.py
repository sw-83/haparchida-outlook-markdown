# SPDX-License-Identifier: MIT
"""Outlook data files for Windows (.pst and .ost), through the optional library libpff (`pypff`).

The library is the only part of this package that is not in the Python standard library; it is loaded only here.
Password-protected files are refused, although the library could open them.
"""
from __future__ import annotations

import struct
from email import message_from_string, policy
from pathlib import Path
from typing import Iterator

from ..body import codec
from ..model import ArchiveError, Attachment, Mail, Person, Skipped
from ..safety import MAX_ATTACHMENT_BYTES, MAX_ITEM_BYTES
from .common import decode_text, is_inline, message_id, message_ids, parse_date, people, plausible

# MAPI property numbers (Microsoft Open Specifications, MS-OXPROPS)
CLASS, IMPORTANCE, SUBJECT = 0x001A, 0x0017, 0x0037
SUBMITTED, DELIVERED, CREATED = 0x0039, 0x0E06, 0x3007
TOPIC, INDEX, HEADERS = 0x0070, 0x0071, 0x007D
MESSAGE_ID, REFERENCES, REPLY_TO_ID = 0x1035, 0x1039, 0x1042
BODY, RTF, HTML, CODEPAGE = 0x1000, 0x1009, 0x1013, 0x3FDE
SENDER_NAME, SENDER_ADDRESS, SENDER_SMTP, FROM_SMTP, FROM_NAME = 0x0C1A, 0x0C1F, 0x5D01, 0x5D02, 0x0042
DISPLAY_NAME, ADDRESS, SMTP, RECIPIENT_KIND = 0x3001, 0x3003, 0x39FE, 0x0C15
ATT_NAME, ATT_LONG_NAME, ATT_METHOD, ATT_MIME, ATT_CID, ATT_HIDDEN, ATT_SIZE = 0x3704, 0x3707, 0x3705, 0x370E, 0x3712, 0x7FFE, 0x0E20
PASSWORD = 0x67FF
ROOTS = {"top of personal folders", "top of outlook data file", "ipm_subtree", "top of information store", "oberste ebene der persönlichen ordner",
         "oberste ebene der outlook-datendatei", "oberste ebene des informationsspeichers", "root - mailbox", "root - public"}


def _library():
    try:
        import pypff
    except ImportError:
        raise ArchiveError("reading .pst and .ost files needs the optional library libpff: pip install libpff-python") from None
    return pypff


class _Props:
    """Properties of one item by number; a broken one counts as missing."""

    def __init__(self, item=None, record_set=None):
        self.items, self.named = {}, {}
        for rs in ([record_set] if record_set is not None else item.record_sets):
            for e in rs.entries:
                number = e.entry_type
                if number is None:
                    continue
                self.items.setdefault(number, e)

    def text(self, number) -> str:
        e = self.items.get(number)
        if e is None:
            return ""
        try:
            return (e.data_as_string or "").rstrip("\x00")
        except Exception:
            return decode_text(self.data(number)).rstrip("\x00") if e.value_type == 0x001E else ""

    def data(self, number) -> bytes:
        e = self.items.get(number)
        try:
            return bytes(e.data or b"") if e is not None else b""
        except Exception:
            return b""

    def number(self, number, default=0) -> int:
        raw = self.data(number)
        return int.from_bytes(raw[:4], "little") if raw else default

    def flag(self, number) -> bool:
        return any(self.data(number)[:2])

    def time(self, number):
        e = self.items.get(number)
        try:
            return plausible(e.data_as_datetime) if e is not None else None
        except Exception:
            return None

    def keywords(self) -> list:
        """Outlook categories: the named property 'Keywords', a list of UTF-16 texts."""
        for number, e in self.items.items():
            if number < 0x8000 or e.value_type != 0x101F:
                continue
            try:
                if e.name_to_id_map_entry.name != "Keywords":
                    continue
            except Exception:
                continue
            return string_list(self.data(number))
        return []


def string_list(raw: bytes) -> list:
    """Multi-value text property: a count, the offsets, then UTF-16 texts."""
    if len(raw) < 4:
        return []
    count = struct.unpack_from("<I", raw)[0]
    if not 0 < count <= 1000 or len(raw) < 4 + 4 * count:
        return []
    starts = [*struct.unpack_from(f"<{count}I", raw, 4), len(raw)]
    parts = [raw[a:b].decode("utf-16-le", "replace").rstrip("\x00").strip() for a, b in zip(starts, starts[1:]) if a <= b]
    return [p for p in parts if p]


def _protection(message_store) -> int:
    """The stored password checksum. A field that is there but cannot be read counts as protected."""
    entry = _Props(message_store).items.get(PASSWORD) if message_store is not None else None
    try:
        return int.from_bytes(bytes(entry.data or b"")[:4], "little") if entry is not None else 0
    except Exception:
        return 1


def read(path: Path) -> Iterator:
    library = _library()
    store = library.file()
    try:
        store.open(str(path))
    except Exception as exc:
        raise ArchiveError(f"cannot be opened ({type(exc).__name__}); close Outlook and work on a copy, or the file is damaged") from None
    try:
        protected = _protection(store.message_store)
        if protected not in (0, 0xFFFFFFFF):
            raise ArchiveError("the file is protected by a password; it is not opened. Remove the password in Outlook, or export without one")
        root = store.root_folder
        if root is not None:
            yield from _folder(root, "", 0)
    finally:
        store.close()


def _each(container, count_name, get_name, folder, what):
    """Children one by one, so that one damaged entry does not hide the others."""
    try:
        count = getattr(container, count_name)
    except Exception as exc:
        yield None, Skipped(folder, "unreadable", f"{what} list: {type(exc).__name__}")
        return
    for n in range(count):
        try:
            yield getattr(container, get_name)(n), None
        except Exception as exc:
            yield None, Skipped(folder, "unreadable", f"{what}: {type(exc).__name__}", f"{what} {n + 1}")


def _folder(folder, path, depth):
    if depth > 60:
        yield Skipped(path, "unreadable", "folders nested too deeply")
        return
    for message, problem in _each(folder, "number_of_sub_messages", "get_sub_message", path, "item"):
        if problem:
            yield problem
            continue
        try:
            yield _item(message, path)
        except Exception as exc:
            yield Skipped(path, "unreadable", type(exc).__name__, _where(message))
    for sub, problem in _each(folder, "number_of_sub_folders", "get_sub_folder", path, "folder"):
        if problem:
            yield problem
            continue
        try:
            name = (sub.name or "").strip()
        except Exception:
            name = ""
        name = (name or "unnamed").replace("/", "_")
        yield from _folder(sub, path if not path and name.casefold() in ROOTS else f"{path}/{name}".strip("/"), depth + 1)


def _where(message) -> str:
    try:
        return f"item id {message.identifier}"
    except Exception:
        return ""


def _item(message, folder):
    p = _Props(message)
    kind, where = (p.text(CLASS) or "IPM.Note").upper(), _where(message)
    if kind.startswith("IPM.NOTE.SMIME.MULTIPARTSIGNED"):
        return _signed(message, folder, where)
    if kind.startswith("IPM.NOTE.SMIME") or kind.startswith("IPM.NOTE.SECURE") or kind.startswith("IPM.NOTE.RPMSG"):
        return Skipped(folder, "encrypted", "S/MIME", where)
    if not (kind == "IPM.NOTE" or kind.startswith("IPM.NOTE.")):
        family = "meeting item" if "APPOINTMENT" in kind or "SCHEDULE" in kind else "delivery or read report" if kind.startswith("REPORT") \
            else {"IPM.CONTACT": "contact", "IPM.TASK": "task", "IPM.DISTLIST": "contact", "IPM.STICKYNOTE": "note", "IPM.ACTIVITY": "journal"}.get(kind, "other item")
        return Skipped(folder, "not_mail", family, where)
    return _mail(message, p, folder, where)


def _signed(message, folder, where):
    """A clearly signed mail keeps its whole content as MIME in its only attachment."""
    from . import eml
    for a, _problem in _each(message, "number_of_attachments", "get_attachment", folder, "attachment"):
        if a is None:
            continue
        data = _content(a, _Props(a).number(ATT_SIZE))
        outer = _mail(message, _Props(message), folder, where)
        head = data[:200].lstrip().lower()
        if head.startswith((b"content-type", b"mime-version")):
            inner = eml.parse(b"Subject: x\r\n" + data, folder, where)
            if isinstance(inner, Mail):
                outer.plain, outer.html, outer.rtf, outer.texts, outer.attachments = inner.plain, inner.html, b"", inner.texts, inner.attachments
                return outer
        break
    return Skipped(folder, "unreadable", "signed mail", where)


def _address(text: str) -> str:
    """Exchange stores internal addresses as /O=…/CN=…; those are not e-mail addresses."""
    text = text.strip()
    return text if "@" in text and not text.startswith("/") else ""


def _mail(message, p, folder, where):
    headers = message_from_string(p.text(HEADERS), policy=policy.compat32) if p.text(HEADERS) else None

    def header(name):
        return str(headers.get(name) or "") if headers is not None else ""

    try:
        subject = message.subject or ""
    except Exception:
        subject = p.text(SUBJECT)
    from_header = people([header("From")])
    email = next(filter(None, map(_address, (p.text(FROM_SMTP), p.text(SENDER_SMTP), p.text(SENDER_ADDRESS)))), "") \
        or (from_header[0].email if from_header else "")
    name = (p.text(FROM_NAME) or p.text(SENDER_NAME) or (from_header[0].name if from_header else "")).strip("'\" ")
    mail = Mail(
        subject=" ".join(subject.split()), sender=Person("" if name.casefold() == email.casefold() else name, email),
        message_id=message_id(p.text(MESSAGE_ID) or header("Message-ID")),
        in_reply_to=next(iter(message_ids(p.text(REPLY_TO_ID) or header("In-Reply-To"))), ""),
        references=message_ids(p.text(REFERENCES) or header("References")), conversation_index=p.data(INDEX).hex(),
        topic=" ".join(p.text(TOPIC).split()), sent=p.time(SUBMITTED) or parse_date(header("Date")), received=p.time(DELIVERED),
        created=p.time(CREATED), folder=folder, categories=p.keywords(), locator=where,
        importance={0: "low", 2: "high"}.get(p.number(IMPORTANCE, 1), "normal"))
    _recipients(message, mail)
    page = codec(p.number(CODEPAGE)) if p.number(CODEPAGE) else ""
    sizes = [len(p.data(n)) for n in (BODY, HTML, RTF)]
    if max(sizes) > MAX_ITEM_BYTES:
        return Skipped(folder, "too_large", f"{max(sizes)} bytes", where)
    body = p.items.get(BODY)
    if body is not None:
        mail.plain = p.text(BODY) or (decode_text(p.data(BODY), page) if body.value_type == 0x001E else "")
    if HTML in p.items:
        mail.html = decode_text(p.data(HTML), page)
    if RTF in p.items and not mail.html:
        try:
            mail.rtf = message.rtf_body or b""          # the library returns it decompressed
        except Exception:
            mail.warnings.append("rtf_unreadable")
    _attachments(message, mail)
    return mail


def _recipients(message, mail):
    try:
        table = message.recipients
        rows = list(table.record_sets) if table is not None else []
    except Exception:
        mail.warnings.append("recipients_unreadable")
        return
    for rs in rows:
        r = _Props(record_set=rs)
        email = _address(r.text(SMTP)) or _address(r.text(ADDRESS))
        name = r.text(DISPLAY_NAME).strip("'\" ")
        if name or email:
            person = Person("" if name.casefold() == email.casefold() else name, email)
            {2: mail.cc, 3: mail.bcc}.get(r.number(RECIPIENT_KIND, 1) & 0xF, mail.to).append(person)


def _attachments(message, mail):
    for n, (a, problem) in enumerate(_each(message, "number_of_attachments", "get_attachment", mail.folder, "attachment"), 1):
        if problem:
            mail.attachments.append(Attachment(f"attachment {n}", problem="unreadable"))
            continue
        q = _Props(a)
        method = q.number(ATT_METHOD, 1)
        name = " ".join((q.text(ATT_LONG_NAME) or q.text(ATT_NAME) or q.text(DISPLAY_NAME) or f"attachment {n}").split())
        kind = {1: "file", 5: "embedded_mail", 6: "ole"}.get(method, "link")
        size = 0
        if kind == "file":
            try:
                size = a.size or 0
            except Exception:
                size = q.number(ATT_SIZE)
        else:
            size = q.number(ATT_SIZE)
        hidden = q.flag(ATT_HIDDEN) or kind == "ole"
        att = Attachment(name, size, q.text(ATT_MIME), kind, is_inline(name, size, q.text(ATT_CID), hidden))
        if kind == "file":
            att.load = lambda a=a, size=size: _content(a, size)
        mail.attachments.append(att)


def _content(attachment, size) -> bytes:
    size = attachment.size or size or 0
    if size > MAX_ATTACHMENT_BYTES:
        raise ValueError("too large")
    attachment.seek_offset(0, 0)
    return attachment.read_buffer(size) if size else b""
