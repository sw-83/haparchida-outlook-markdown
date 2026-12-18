# SPDX-License-Identifier: MIT
"""One neutral mail record, whatever file it came from. Readers fill it; nothing else knows the formats."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional


class ArchiveError(Exception):
    """The archive as a whole cannot or must not be read. The message is shown to the user."""


@dataclass
class Person:
    name: str = ""
    email: str = ""

    @property
    def label(self) -> str:
        return self.name or self.email

    def as_dict(self) -> dict:
        return {"name": self.name, "email": self.email}


@dataclass
class Attachment:
    name: str
    size: int = 0
    mime: str = ""
    kind: str = "file"                                  # file, embedded_mail, link, ole
    inline: bool = False                                # signature logos, pictures pasted into the text
    load: Optional[Callable[[], bytes]] = None          # content, read only when needed
    sha256: str = ""
    problem: str = ""

    def as_dict(self) -> dict:
        out = {"name": self.name, "size": self.size, "type": self.mime, "kind": self.kind, "inline": self.inline,
               "sha256": self.sha256}
        if self.problem:
            out["problem"] = self.problem
        return out


@dataclass
class Mail:
    """Times are timezone-aware UTC. `conversation_index` is lower-case hex."""
    subject: str = ""
    sender: Person = field(default_factory=Person)
    to: list = field(default_factory=list)
    cc: list = field(default_factory=list)
    bcc: list = field(default_factory=list)
    message_id: str = ""
    in_reply_to: str = ""
    references: list = field(default_factory=list)
    conversation_index: str = ""
    topic: str = ""
    sent: Optional[datetime] = None
    received: Optional[datetime] = None
    created: Optional[datetime] = None
    folder: str = ""
    categories: list = field(default_factory=list)
    importance: str = "normal"
    plain: str = ""
    html: str = ""
    rtf: bytes = b""
    texts: list = field(default_factory=list)           # [(plain, html)] when the mail is several texts in a row
    attachments: list = field(default_factory=list)
    locator: str = ""                                   # where in the archive, for problem reports
    warnings: list = field(default_factory=list)


@dataclass
class Skipped:
    """An item that is not turned into a note, with the reason. Never silent."""
    folder: str
    reason: str                                         # not_mail, encrypted, unreadable, too_large
    detail: str = ""
    locator: str = ""
