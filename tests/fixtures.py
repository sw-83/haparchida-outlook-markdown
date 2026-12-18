# SPDX-License-Identifier: MIT
"""Invented mails written as .eml, .mbox and .olm, and a stand-in for the PST library. No real data."""
import base64
import struct
import zipfile
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

EXAMPLE_ID = "<minutes-7fta00qy@example.com>"          # gives the ID 3844d8a0 of the example note
EXAMPLE_TEXT = """Hello all,

please find attached the minutes of today's project meeting.

Open points:
- Q1 schedule: decision by 22 January
- Deliverable checklist: updated version by Friday

Best regards
Alex"""


def at(*args):
    return datetime(*args, tzinfo=timezone.utc)


def example(**changes) -> dict:
    """The mail behind examples/notes: the same content as the macro's example."""
    m = {"subject": "RE: Project meeting minutes", "from": ("Alex Example", "alex@example.com"), "to": [("Kim Sample", "kim@example.org")],
         "cc": [], "id": EXAMPLE_ID, "reply_to": "", "references": [], "topic": "Project meeting minutes", "date": at(2026, 1, 15, 10, 30),
         "text": EXAMPLE_TEXT, "html": "", "folder": "Inbox", "categories": ["Project", "Minutes"], "index": b"",
         "files": [("Minutes_2026-01-15.pdf", "application/pdf", b"%PDF-1.4 invented".ljust(245 * 1024, b" "))]}
    m.update(changes)
    return m


def mail(n: int, text: str = "Text.", **changes) -> dict:
    base = {"subject": f"Subject {n}", "topic": "", "id": f"<m{n}@example.com>", "text": text, "categories": [], "files": [],
            "date": at(2026, 2, 1 + n % 27, 9, n % 60)}
    return example(**{**base, **changes})


def eml(m: dict) -> bytes:
    msg = EmailMessage()
    msg["From"] = f'"{m["from"][0]}" <{m["from"][1]}>'
    msg["To"] = ", ".join(f'"{n}" <{a}>' for n, a in m["to"])
    if m["cc"]:
        msg["Cc"] = ", ".join(f'"{n}" <{a}>' for n, a in m["cc"])
    msg["Subject"] = m["subject"]
    if m["date"]:
        msg["Date"] = format_datetime(m["date"])
    for header, value in (("Message-ID", m["id"]), ("In-Reply-To", m["reply_to"]), ("References", " ".join(m["references"])),
                          ("Thread-Topic", m["topic"]), ("Keywords", ", ".join(m["categories"])),
                          ("Thread-Index", base64.b64encode(m["index"]).decode())):
        if value:
            msg[header] = value
    msg.set_content(m["text"] + "\n")
    if m["html"]:
        msg.add_alternative(m["html"], subtype="html")
    for name, mime, data in m["files"]:
        main, sub = mime.split("/")
        msg.add_attachment(data, maintype=main, subtype=sub, filename=name)
    return msg.as_bytes()


def write_eml(folder: Path, mails: list) -> Path:
    for n, m in enumerate(mails):
        target = folder / m["folder"]
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{n:04d}.eml").write_bytes(eml(m))
    return folder


def write_mbox(path: Path, mails: list) -> Path:
    with path.open("wb") as fh:
        for m in mails:
            body = eml(m).replace(b"\nFrom ", b"\n>From ")
            fh.write(b"From alex@example.com Thu Jan 15 10:30:00 2026\n" + body.rstrip(b"\n") + b"\n\n")
    return path


def olm_xml(m: dict, urls=()) -> str:
    def people(tag, rows):
        inner = "".join(f"<emailAddress OPFContactEmailAddressAddress={quoteattr(a)} OPFContactEmailAddressName={quoteattr(n)}"
                        ' OPFContactEmailAddressType="0"/>' for n, a in rows)
        return f"<OPFMessageCopy{tag}>{inner}</OPFMessageCopy{tag}>" if rows else ""

    def field(tag, value):
        return f'<OPFMessageCopy{tag} xml:space="preserve">{escape(value)}</OPFMessageCopy{tag}>' if value else ""
    when = m["date"].strftime("%Y-%m-%dT%H:%M:%S") if m["date"] else ""
    files = "".join(f"<messageAttachment OPFAttachmentName={quoteattr(name)} OPFAttachmentContentType={quoteattr(mime)}"
                    f" OPFAttachmentURL={quoteattr(url)} OPFAttachmentContentFileSize=\"{len(data):E}\"/>"
                    for (name, mime, data), url in zip(m["files"], urls))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<emails elementCount="1"><email xml:space="preserve">'
            + field("Body", m["text"]) + people("FromAddresses", [m["from"]]) + field("HTMLBody", m["html"])
            + field("MessageID", m["id"].strip("<>")) + field("InReplyTo", m["reply_to"].strip("<>"))
            + field("References", " ".join(m["references"])) + field("ReceivedTime", when) + field("SentTime", when)
            + field("Subject", m["subject"]) + field("ThreadTopic", m["topic"]) + field("ThreadIndex", base64.b64encode(m["index"]).decode())
            + people("ToAddresses", m["to"]) + people("CCAddresses", m["cc"])
            + ("<OPFMessageCopyCategoryList>" + "".join(f"<category OPFCategoryCopyName={quoteattr(c)}/>" for c in m["categories"])
               + "</OPFMessageCopyCategoryList>" if m["categories"] else "")
            + (f"<OPFMessageCopyAttachmentList>{files}</OPFMessageCopyAttachmentList>" if files else "")
            + "<OPFMessageIsCalendarMessage>0</OPFMessageIsCalendarMessage></email></emails>")


def write_olm(path: Path, mails: list, extra=()) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Categories.xml", "<categories/>")
        for n, m in enumerate(mails):
            base = f"Local/com.microsoft.__Messages/{m['folder']}"
            urls = [f"{base}/com.microsoft.__Attachments/{n}_{k}" for k in range(len(m["files"]))]
            z.writestr(f"{base}/message_{n:05d}.xml", olm_xml(m, urls))
            for url, (_name, _mime, data) in zip(urls, m["files"]):
                z.writestr(url, data)
        for name, data in extra:
            z.writestr(name, data)
    return path


# ── stand-in for pypff ────────────────────────────────────────────────────────

class Entry:
    def __init__(self, number, value, name=""):
        self.entry_type, self.value, self.name = number, value, name
        self.value_type = 0x001F if isinstance(value, str) else 0x0040 if isinstance(value, datetime) else 0x101F if isinstance(value, list) \
            else 0x0003 if isinstance(value, int) else 0x0102

    @property
    def data(self):
        if isinstance(self.value, str):
            return self.value.encode("utf-16-le")
        if isinstance(self.value, int):
            return struct.pack("<I", self.value)
        if isinstance(self.value, list):
            parts = [v.encode("utf-16-le") for v in self.value]
            starts = [4 + 4 * len(parts) + sum(map(len, parts[:i])) for i in range(len(parts))]
            return struct.pack(f"<{len(parts) + 1}I", len(parts), *starts) + b"".join(parts)
        return self.value

    @property
    def data_as_string(self):
        if not isinstance(self.value, str):
            raise OSError("not a string")
        return self.value

    @property
    def data_as_datetime(self):
        if not isinstance(self.value, datetime):
            raise OSError("not a time")
        return self.value.replace(tzinfo=None)

    @property
    def name_to_id_map_entry(self):
        return self if self.name else None


class RecordSet:
    def __init__(self, values):
        self.entries = [Entry(*((k, v) if not isinstance(k, tuple) else (k[0], v, k[1]))) for k, v in values.items() if v not in ("", None, [])]


class Item:
    def __init__(self, values):
        self.record_sets, self.identifier = [RecordSet(values)], 7


class PstAttachment(Item):
    def __init__(self, values, data=b""):
        super().__init__(values)
        self._data, self.size = data, len(data)

    def seek_offset(self, offset, whence):
        pass

    def read_buffer(self, size):
        return self._data[:size]


class PstMessage(Item):
    def __init__(self, m):
        kind = {"embedded_mail": 5}
        super().__init__({0x1A: m.get("class", "IPM.Note"), 0x37: "\x01\x05" + m["subject"], 0x70: m["topic"], 0x71: m["index"], 0x1035: m["id"],
                          0x1042: m["reply_to"], 0x1039: " ".join(m["references"]), 0x0C1A: m["from"][0], 0x0C1F: "/O=ORG/CN=ALEX",
                          0x5D01: m["from"][1], 0x39: m["date"], 0x0E06: m["date"], 0x1000: m["text"].replace("\n", "\r\n"),
                          0x1013: m["html"].encode("cp1252"), 0x3FDE: 1252, 0x7D: m.get("headers", ""), (0x8005, "Keywords"): m["categories"],
                          0x1009: m.get("rtf", b"")})
        self.subject, self.rtf_body = m["subject"], m.get("rtf", b"")
        self._attachments = [PstAttachment({0x3705: kind.get(mime, 1), 0x3707: name, 0x370E: mime}, data) for name, mime, data in m["files"]]
        self.number_of_attachments = len(self._attachments)
        rows = [(n, a, 1) for n, a in m["to"]] + [(n, a, 2) for n, a in m["cc"]]
        self.recipients = Item({})
        self.recipients.record_sets = [RecordSet({0x3001: n, 0x3003: "/O=ORG/CN=X", 0x39FE: a, 0x0C15: k}) for n, a, k in rows]

    def get_attachment(self, n):
        return self._attachments[n]


class PstFolder:
    def __init__(self, name, mails=(), folders=(), damaged=()):
        self.name, self._mails, self._folders, self._damaged = name, list(mails), list(folders), set(damaged)
        self.number_of_sub_messages, self.number_of_sub_folders = len(self._mails), len(self._folders)

    def get_sub_message(self, n):
        if n in self._damaged:
            raise OSError("damaged")
        return PstMessage(self._mails[n])

    def get_sub_folder(self, n):
        return self._folders[n]


class FakePypff:
    """Enough of pypff for the reader. `password` is the stored checksum."""

    def __init__(self, root, password=0):
        self.root_folder, self.message_store, self.closed = root, Item({0x67FF: password}), False

    def file(self):
        return self

    def open(self, path):
        pass

    def close(self):
        self.closed = True


def pst_tree(mails: list, damaged=()) -> PstFolder:
    names = list(dict.fromkeys(m["folder"] for m in mails))
    return PstFolder(None, folders=[PstFolder("Top of Personal Folders", folders=[
        PstFolder(n, [m for m in mails if m["folder"] == n], damaged=damaged) for n in names])])


# ── the conversation in examples/archive ──────────────────────────────────────

def conversation() -> list:
    """Five invented mails: a question, its answer, an approval, a forward that names a container, and a reply to a mail that is missing."""
    alex, kim, jo = ("Alex Example", "alex@example.com"), ("Kim Sample", "kim@example.org"), ("Jo Placeholder", "jo@example.net")
    sheet = "ABC-ARC-ZZ-01-DR-A-0101"
    question = "Hello Kim,\n\nthe door in axis C is 10 cm too narrow on the level 1 plan.\nCan you correct it by Friday?\n\nBest regards\nAlex"
    quoted = f"From: Alex Example <alex@example.com>\nSent: Monday, 12 January 2026 09:05\nTo: Kim Sample\nSubject: Door in axis C\n\n{question}"
    answer = "Hello Alex,\n\nthe door is now 1.01 m wide. The new sheet is attached.\n\nBest regards\nKim"
    base = {"categories": [], "files": [], "topic": "", "folder": "Inbox"}
    return [
        example(**{**base, "id": "<door-1@example.com>", "from": alex, "to": [kim], "date": at(2026, 1, 12, 9, 5), "subject": "Door in axis C", "text": question}),
        example(**{**base, "id": "<door-2@example.org>", "from": kim, "to": [alex], "date": at(2026, 1, 14, 15, 40), "subject": "RE: Door in axis C",
                   "text": f"{answer}\n\n{quoted}", "reply_to": "<door-1@example.com>", "references": ["<door-1@example.com>"],
                   "files": [(f"{sheet}_P02.pdf", "application/pdf", b"%PDF-1.4 invented".ljust(180 * 1024, b" "))]}),
        example(**{**base, "id": "<door-ok@example.com>", "from": alex, "to": [kim], "date": at(2026, 1, 14, 17, 5), "subject": "RE: Door in axis C",
                   "text": f"Hello Kim,\n\nthank you. {sheet} P02 is approved for construction.\n\nBest regards\nAlex", "reply_to": "<door-2@example.org>",
                   "references": ["<door-1@example.com>", "<door-2@example.org>"]}),
        example(**{**base, "id": "<door-3@example.com>", "from": alex, "to": [jo], "date": at(2026, 1, 15, 8, 20), "subject": f"FW: Door in axis C ({sheet})",
                   "text": f"Hello Jo,\n\nplease use P02 for the door order.\n\nBest regards\nAlex\n\nFrom: Kim Sample <kim@example.org>\nSent: Wednesday, 14 January 2026 15:40\n"
                           f"To: Alex Example\nSubject: RE: Door in axis C\n\n{answer}", "references": ["<door-1@example.com>", "<door-2@example.org>"]}),
        example(**{**base, "id": "<coffee@example.net>", "from": jo, "to": [alex], "date": at(2026, 1, 16, 10, 0), "subject": "RE: Coffee machine",
                   "text": "It is being repaired and will be back on Monday.\n\nFrom: Alex Example <alex@example.com>\nSent: Friday, 16 January 2026 09:10\n"
                           "To: Jo Placeholder\nSubject: Coffee machine\n\nHello Jo, where did the coffee machine on the second floor go?"}),
    ]
