# SPDX-License-Identifier: MIT
"""Limits and refusals: where output may go, how names become file names, how much is read."""
from __future__ import annotations

import os
import re
from pathlib import Path

MAX_ITEM_BYTES = 64 * 1024 * 1024           # one mail (without attachments from an .olm or .pst)
MAX_ATTACHMENT_BYTES = 512 * 1024 * 1024    # one attachment that is hashed or saved
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}

# Folders left out unless asked for, by folder name in several languages (lower case).
DISCARD_FOLDERS = {
    "deleted items", "deleted messages", "trash", "bin", "gelöschte elemente", "gelöschte objekte", "papierkorb",
    "éléments supprimés", "corbeille", "posta eliminata", "elementos eliminados", "verwijderde items", "지운 편지함",
    "junk", "junk email", "junk e-mail", "junk-e-mail", "spam", "courrier indésirable", "posta indesiderata",
    "correo no deseado", "ongewenste e-mail", "정크 메일",
    "drafts", "entwürfe", "brouillons", "bozze", "borradores", "concepten", "임시 보관함",
    "outbox", "postausgang", "boîte d'envoi", "posta in uscita", "bandeja de salida", "postvak uit", "보낼 편지함",
}
STANDARD_FOLDERS = DISCARD_FOLDERS | {
    "inbox", "posteingang", "boîte de réception", "posta in arrivo", "bandeja de entrada", "postvak in", "받은 편지함",
    "sent", "sent items", "sent messages", "gesendete elemente", "gesendete objekte", "éléments envoyés", "posta inviata",
    "elementos enviados", "verzonden items", "보낸 편지함", "archive", "archiv",
}


def git_root(path: Path):
    """The git repository or worktree that holds this path, or None. Works for folders that do not exist yet."""
    p = Path(os.path.realpath(path))
    for folder in (p, *p.parents):
        if (folder / ".git").exists():
            return folder
    return None


def is_discard_folder(folder: str) -> bool:
    return any(part.strip().casefold() in DISCARD_FOLDERS for part in folder.split("/"))


def _clip_units(text: str, limit: int) -> str:
    """At most `limit` UTF-16 units, as VBA and Windows count them, without cutting a character in half."""
    if len(text) <= limit // 2:
        return text
    units, out = 0, []
    for ch in text:
        units += 2 if ord(ch) > 0xFFFF else 1
        if units > limit:
            break
        out.append(ch)
    return "".join(out)


def safe_file_part(text: str, limit: int) -> str:
    """Part of a file name on every system: the same rules as the macro's SafeFilePart."""
    out = "".join(" " if ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF
                  else "_" if c in "\\/:*?\"<>|#^[]%;{}" else c for c in text)
    out = re.sub(" {2,}", " ", out).strip(" ")
    out = _clip_units(out, limit).rstrip(". ")
    return out or "no_subject"


def safe_folder_name(text: str) -> str:
    out = re.sub(r"[^A-Za-z0-9_-]", "_", text.strip()) or "uncategorized"
    return out + "_" if out.upper() in RESERVED else out


def safe_extension(name: str) -> str:
    m = re.search(r"\.([A-Za-z0-9]{1,10})$", name or "")
    return "." + m.group(1).lower() if m else ".bin"


def one_line(text: str) -> str:
    return re.sub(r"[\r\n\t]", " ", text or "").strip()
