# SPDX-License-Identifier: MIT
"""Outlook for Mac archives (.olm): a ZIP file with one XML file per mail. Standard library only.

Microsoft publishes no specification. The names used here were taken from archives written by Outlook 16 for Mac
and agree with two open-source readers (see THIRD_PARTY_NOTICES.md). The file is treated as untrusted: nothing is
unpacked to disk by its own name, sizes are limited, and XML with a document type (entities) is refused.
"""
from __future__ import annotations

import base64
import binascii
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from ..model import ArchiveError, Attachment, Mail, Person, Skipped
from ..safety import MAX_ATTACHMENT_BYTES, MAX_ITEM_BYTES
from .common import is_inline, message_id, message_ids, plausible

MESSAGE = re.compile(r"(?:^|/)com\.microsoft\.__Messages/(?:(.*)/)?message_\d+\.xml$")
BAD_CHAR = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
CHAR_REF = re.compile(r"&#(?:x([0-9a-fA-F]{1,8})|(\d{1,10}));")


class _NoDoctype(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ArchiveError("document type in XML")


def _parse(raw: bytes) -> ET.Element:
    return ET.fromstring(raw, parser=ET.XMLParser(target=_NoDoctype()))


def _repair(raw: bytes) -> bytes:
    """Without the control characters that some exports contain and XML does not allow."""
    def ref(m):
        n = int(m.group(1), 16) if m.group(1) else int(m.group(2))
        return "" if n > 0x10FFFF or BAD_CHAR.match(chr(n)) else m.group(0)
    text = raw.decode("utf-8", "replace")
    return CHAR_REF.sub(ref, BAD_CHAR.sub("", text)).encode("utf-8")


def read(path: Path) -> Iterator:
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArchiveError(f"not a readable .olm file ({type(exc).__name__})") from None
    with archive:
        infos = archive.infolist()
        mails = [(m.group(1) or "", i) for i in infos for m in [MESSAGE.search(i.filename)] if m]
        if any(i.flag_bits & 1 for _, i in mails):
            raise ArchiveError("the archive is encrypted; it is not opened")
        if not mails and not any("com.microsoft.__" in i.filename for i in infos):
            raise ArchiveError("a ZIP file, but not an Outlook for Mac archive")
        names = {i.filename: i for i in infos}
        for folder, info in mails:
            yield from _item(archive, names, folder, info)


def _item(archive, names, folder, info):
    locator = posixpath.basename(info.filename)
    if info.file_size > MAX_ITEM_BYTES:
        yield Skipped(folder, "too_large", f"{info.file_size} bytes", locator)
        return
    warnings = []
    try:
        with archive.open(info) as fh:
            raw = fh.read(MAX_ITEM_BYTES + 1)
        if len(raw) > MAX_ITEM_BYTES:
            yield Skipped(folder, "too_large", "", locator)
            return
        try:
            root = _parse(raw)
        except ET.ParseError:
            root = _parse(_repair(raw))
            warnings.append("repaired_xml")
    except (ArchiveError, ET.ParseError, zipfile.BadZipFile, OSError, EOFError, NotImplementedError, RuntimeError, ValueError) as exc:
        yield Skipped(folder, "unreadable", str(exc) if isinstance(exc, ArchiveError) else type(exc).__name__, locator)
        return
    except Exception as exc:                            # zlib.error and other decompression faults
        yield Skipped(folder, "unreadable", type(exc).__name__, locator)
        return
    items = [root] if root.tag == "email" else root.findall("email")
    if not items:
        yield Skipped(folder, "unreadable", "no mail in the file", locator)
    for element in items:
        try:
            result = _mail(archive, names, element, folder, locator)
        except Exception as exc:
            result = Skipped(folder, "unreadable", type(exc).__name__, locator)
        if isinstance(result, Mail):
            result.warnings += warnings
        yield result


def _time(text: str):
    """Times are stored as UTC without a zone."""
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)", text or "")
    try:
        return plausible(datetime(*map(int, m.groups()), tzinfo=timezone.utc)) if m else None
    except ValueError:
        return None


def _size(text: str) -> int:
    """Sizes are written like 5.0614E4."""
    try:
        return max(0, int(float(text or 0)))
    except (ValueError, OverflowError):
        return 0


def _index(text: str) -> str:
    """The conversation index as hex; stored as base64 or hex."""
    value = "".join((text or "").split())
    if re.fullmatch(r"[0-9a-fA-F]{44,}", value):
        return value.lower()
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return ""
    return raw.hex() if len(raw) >= 22 else ""


def _mail(archive, names, element, folder, locator):
    def text(name):
        return element.findtext("OPFMessageCopy" + name) or ""

    def persons(name):
        out = []
        for e in element.iterfind(f"OPFMessageCopy{name}/emailAddress"):
            label, address = (e.get("OPFContactEmailAddressName") or "").strip(), (e.get("OPFContactEmailAddressAddress") or "").strip()
            address = address if "@" in address else ""
            if label or address:
                out.append(Person("" if label.casefold() == address.casefold() else label, address))
        return out

    if (element.findtext("OPFMessageIsCalendarMessage") or "0").strip().lower() in ("1", "1e0", "true"):
        return Skipped(folder, "not_mail", "meeting item", locator)
    sender = persons("FromAddresses") or persons("SenderAddress")
    references = message_ids(text("References"))
    mail = Mail(
        subject=" ".join(text("Subject").split()), sender=sender[0] if sender else Person(), to=persons("ToAddresses"),
        cc=persons("CCAddresses"), bcc=persons("BCCAddresses"), message_id=message_id(text("MessageID")),
        in_reply_to=message_id(text("InReplyTo").split(" ")[0]), references=references, conversation_index=_index(text("ThreadIndex")),
        topic=" ".join(text("ThreadTopic").split()), sent=_time(text("SentTime")), received=_time(text("ReceivedTime")),
        created=_time(text("ModDate")), folder=folder, plain=text("Body"), html=text("HTMLBody"), locator=locator,
        categories=[c.get("OPFCategoryCopyName") for c in element.iterfind("OPFMessageCopyCategoryList/category")
                    if c.get("OPFCategoryCopyName")])
    priority = _size(element.findtext("OPFMessageGetPriority") or "3")
    mail.importance = "high" if priority in (1, 2) else "low" if priority in (4, 5) else "normal"
    for n, a in enumerate(element.iterfind("OPFMessageCopyAttachmentList/messageAttachment"), 1):
        name = " ".join((a.get("OPFAttachmentName") or f"attachment {n}").split())
        info = names.get(a.get("OPFAttachmentURL") or "")
        size = info.file_size if info else _size(a.get("OPFAttachmentContentFileSize"))
        mime = a.get("OPFAttachmentContentType") or ""
        att = Attachment(name, size, mime, "embedded_mail" if mime == "message/rfc822" else "file",
                         is_inline(name, size, a.get("OPFAttachmentContentID") or ""))
        if info is None:
            att.problem = "content is not in the archive"
        elif info.flag_bits & 1:
            att.problem = "encrypted"
        else:
            att.load = lambda i=info: _content(archive, i)
        mail.attachments.append(att)
    return mail


def _content(archive, info) -> bytes:
    with archive.open(info) as fh:
        data = fh.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ValueError("too large")
    return data
