# SPDX-License-Identifier: MIT
"""Readers: each opens one kind of file read-only and yields Mail and Skipped items."""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Iterator, Union

from ..model import ArchiveError, Mail, Skipped

FORMATS = {".pst": "pst", ".ost": "ost", ".olm": "olm", ".eml": "eml", ".mbox": "mbox", ".mbx": "mbox"}


def detect(path: Path) -> str:
    """pst, ost, olm, eml, mbox, or folder (of .eml files). Content decides before the file name."""
    if path.is_dir():
        if (path / "mbox").is_file():                   # Apple Mail exports 'Name.mbox' as a folder
            return "mbox"
        return "folder"
    if not path.is_file():
        raise ArchiveError("file not found")
    try:
        with path.open("rb") as fh:
            head = fh.read(512)
    except PermissionError:
        raise ArchiveError("access denied by the operating system; this tool does not try to get around that") from None
    except OSError as exc:
        raise ArchiveError(f"cannot be opened ({exc.strerror or type(exc).__name__})") from None
    if head.startswith(b"!BDN"):
        return "ost" if path.suffix.lower() == ".ost" else "pst"
    if zipfile.is_zipfile(path):
        return "olm"
    if head.startswith(b"From "):
        return "mbox"
    kind = FORMATS.get(path.suffix.lower())
    if kind in ("pst", "ost", "olm"):
        raise ArchiveError(f"not a readable .{kind} file (wrong signature, damaged, or encrypted)")
    if kind == "eml" or (kind is None and head[:1].isascii() and b":" in head):
        return "eml"
    if kind == "mbox" and not head.strip():
        return "mbox"
    raise ArchiveError("unknown format; supported are .pst, .ost, .olm, .eml, .mbox and folders of .eml files")


def read(path: Path, kind: str = "") -> Iterator[Union[Mail, Skipped]]:
    kind = kind or detect(path)
    if kind in ("pst", "ost"):
        from . import pst
        return pst.read(path)
    if kind == "olm":
        from . import olm
        return olm.read(path)
    from . import eml
    if kind == "mbox":
        return eml.read_mbox(path / "mbox" if path.is_dir() else path, folder=path.stem)
    if kind == "folder":
        return eml.read_folder(path)
    return eml.read_file(path)
