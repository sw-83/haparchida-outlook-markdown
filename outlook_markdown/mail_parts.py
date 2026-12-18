# SPDX-License-Identifier: MIT
"""What is inside a mail body, and how mails belong together.

Replies and forwards carry earlier mails in their text, so the same words appear again and again and
old text can be mistaken for what the sender wrote now. This module:

  parse_body()      splits a body into the sender's own text and one segment per earlier mail
  classify()        decides the role (new, reply, forward, ...) from structure and identifiers;
                    the subject is only one signal, and a disagreement is reported
  learn_boilerplate(), main_text()   own text without signature and repeated disclaimers
  link_mails()      links mails by their original identifiers, strongest first, then by quoted text;
                    earlier mails that are not in the archive become history records, stored once

Standard library only. Nothing here reads files or uses the network.
"""
from __future__ import annotations

import collections
import difflib
import hashlib
import re
import unicodedata
import zlib

# ── labels of quoted header blocks, by field (extend here for other languages) ─
LABELS = {
    "from": ("von", "from", "de", "da", "van", "absender", "보낸 사람", "보낸사람"),
    "date": ("gesendet", "sent", "datum", "date", "envoyé", "envoye", "inviato", "data", "enviado", "fecha",
             "verzonden", "보낸 날짜", "날짜"),
    "to": ("an", "to", "à", "a", "para", "aan", "받는 사람", "받는사람"),
    "cc": ("cc", "kopie", "copie", "copia", "참조"),
    "subject": ("betreff", "subject", "objet", "oggetto", "asunto", "onderwerp", "제목"),
}
LABEL_MAP = {label: field for field, labels in LABELS.items() for label in labels}
LABEL_LINE = re.compile(r"^[\s*_]*([^\s:：*_][^:：]{0,18}?)[\s*_]*[:：][\s*_]*(.*)$")
SEP_REPLY = re.compile(r"^\s*-{2,}\s*(original message|urspr(ü|ue)ngliche nachricht|message d'origine|messaggio originale|"
                       r"mensaje original|oorspronkelijk bericht)\s*-{2,}\s*$", re.I)
SEP_FORWARD = re.compile(r"^\s*(-{2,}\s*(forwarded message|weitergeleitete nachricht|message transf(é|e)r(é|e)|messaggio inoltrato|"
                         r"mensaje reenviado|doorgestuurd bericht)\s*-{2,}|begin forwarded message:?|"
                         r"anfang der weitergeleiteten nachricht:?)\s*$", re.I)
SEP_LINE = re.compile(r"^\s*_{20,}\s*$")
ATTRIBUTION = re.compile(r"^\s*(am|on|le|il|el|op)\s.{6,140}\s(schrieb|wrote|a (é|e)crit|ha scritto|escribi(ó|o)|schreef)\b.{0,100}:\s*$", re.I)
WEAK_ATTRIBUTION = re.compile(r"^\s*\S.{2,80}\s(schrieb|wrote):\s*$", re.I)

# ── roles ─────────────────────────────────────────────────────────────────────
PREFIX = re.compile(r"^\s*(?:\[[^\]]{1,20}\]\s*)?(re|aw|antw|sv|wg|fw|fwd|tr|vs|wtr)\s*(?:\[\d+\])?\s*:", re.I)
FORWARD_PREFIXES = ("wg", "fw", "fwd", "tr", "wtr")
AUTO_SUBJECT = re.compile(r"^\s*(?:\[[^\]]*\]\s*)?(automatische antwort|automatic reply|auto ?reply|abwesenheit|abwesenheitsnotiz|"
                          r"out of (the )?office|nicht im b(ü|ue)ro|r(é|e)ponse automatique|risposta automatica|"
                          r"respuesta autom(á|a)tica)\b", re.I)
NOTIFY_SENDER = re.compile(r"<?(no-?reply|do-?not-?reply|noreply|notifications?|notify|mailer-daemon|postmaster|automailer)[^@<]*@", re.I)
NOTIFY_SUBJECT = re.compile(r"(\[ticket#|hat eine nachricht gesendet|sent you a message|you've been assigned|you have been assigned|"
                            r"undeliverable|unzustellbar|delivery status|zustellung fehlgeschlagen|^\s*gelesen:|^\s*read:|"
                            r"lesebest(ä|ae)tigung|read receipt)", re.I)
INLINE_HINT = re.compile(r"(siehe unten|anmerkungen? (unten|im text)|antworten? (unten|im text)|in (rot|blau|gr(ü|ue)n)\b|"
                         r"see (my )?(comments? )?below|comments? below|answers? below|\binline\b)", re.I)

# ── signature ─────────────────────────────────────────────────────────────────
CLOSING = re.compile(r"^\s*(mit )?(freundlichen|freundliche|viele|beste|besten|liebe|herzliche|sch(ö|oe)ne)\s+gr(ü|ue)(ß|ss)(e|en)\b.{0,30}$"
                     r"|^\s*(mfg|vg|lg|gru(ß|ss)|best regards|kind regards|regards|best wishes|many thanks|cheers|cordialement|"
                     r"distinti saluti|saludos|met vriendelijke groet(en)?)\b[,.! ]*.{0,30}$", re.I)
DEVICE_FOOTER = re.compile(r"^\s*(von meinem .{2,40} gesendet|gesendet von .{2,40}|sent from (my )?.{2,40}|get outlook for .{2,20})\s*$", re.I)
POSTSCRIPT = re.compile(r"^\s*p\.?\s?s\.?\s*[:\-]?\s", re.I)

# ── helpers ───────────────────────────────────────────────────────────────────

def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").replace("ß", "ss")
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


def strip_prefix(line: str):
    """(line without '>' quoting, quoting depth)."""
    m = re.match(r"^((?:\s?>)+)\s?", line)
    return (line[m.end():], m.group(1).count(">")) if m else (line, 0)


def label_of(line: str):
    m = LABEL_LINE.match(line)
    if not m:
        return None
    field = LABEL_MAP.get(m.group(1).strip().casefold())
    return (field, m.group(2).strip()) if field else None


def header_block(lines: list, i: int):
    """(fields, index after the block) if a quoted mail header starts at line i: a sender plus at least
    two of date, to, cc, subject. One label is not enough: signatures contain 'Von: 8-17 Uhr'."""
    fields, j, last, wrapped = {}, i, None, 0
    while j < len(lines) and j - i < 14:
        found = label_of(lines[j])
        if found:
            field, value = found
            if field in fields:
                break
            fields[field], last, wrapped = value, field, 0
        elif lines[j].strip() and last in ("to", "cc") and wrapped < 3 and re.search(r"[;@<,]", lines[j]):
            fields[last] += " " + lines[j].strip()     # long recipient lists wrap
            wrapped += 1
        else:
            break
        j += 1
    others = sum(k in fields for k in ("date", "to", "cc", "subject"))
    if "from" in fields and others >= 2 and (not fields.get("date") or re.search(r"\d", fields["date"])):
        return fields, j
    return None


def separator(line: str):
    if SEP_FORWARD.match(line):
        return "forward"
    if SEP_REPLY.match(line):
        return "reply"
    return "line" if SEP_LINE.match(line) else None


def attribution(plain: list, depths: list, i: int):
    """Number of lines of an 'Am ... schrieb ...:' line at i (0 if none). Mail clients wrap it."""
    one = plain[i].strip()
    nxt = next((k for k in range(i + 1, min(i + 3, len(plain))) if plain[k].strip()), None)
    quoted_below = nxt is not None and depths[nxt] > depths[i]
    if ATTRIBUTION.match(one) and (quoted_below or re.search(r"\d", one)):     # 'On Tuesday the client wrote to us about the door:' has no date
        return 1
    if i + 1 < len(plain) and re.match(r"^\s*(am|on|le|il|el|op)\s", one, re.I) and re.search(r"\d", one) \
            and ATTRIBUTION.match(one + " " + plain[i + 1].strip()):
        return 2
    if WEAK_ATTRIBUTION.match(one) and quoted_below:
        return 1
    return 0


def _wrapped(lines: list, depths: list, k: int, goes_on: bool) -> bool:
    """Is line k the rest of the quoted line above it? Mail programs break long quoted lines and leave out the '>'.
    `goes_on`: the line above is such a rest itself. It may then end with a full stop and still go on."""
    above, line = lines[k - 1].rstrip() if k else "", lines[k].strip()
    if not k or not (depths[k - 1] or goes_on) or not strip_prefix(above)[0].strip():
        return False
    full = len(above) + 1 + len(line.split()[0]) > 66
    if above[-1] in ".!?:;":
        return goes_on and full
    return full or line[0].islower()


def parse_body(body: str) -> dict:
    """{'own', 'quoted', 'marker', 'segments', 'inline'}. Segments are the earlier mails, newest first,
    each with kind (reply, forward, unknown), marker, from, date, to, cc, subject, text."""
    lines = (body or "").split("\n")
    stripped = [strip_prefix(l) for l in lines]
    plain, depths = [s[0] for s in stripped], [s[1] for s in stripped]
    marks, i = [], 0
    while i < len(lines) and len(marks) < MAX_SEGMENTS:
        if not plain[i].strip():
            i += 1
            continue
        sep = separator(plain[i])
        j = i + 1 if sep else i
        while sep and j < len(lines) and not plain[j].strip():
            j += 1
        block = header_block(plain, j) if j < len(lines) else None
        if block and not sep and "subject" not in block[0] and not any("@" in block[0].get(k, "") for k in ("from", "to", "cc")):
            block = None                                # 'From: Berlin / To: Munich / Date: ...' is a list, not a mail
        if block:
            marks.append({"start": i, "body": block[1], "kind": sep if sep in ("reply", "forward") else "unknown",
                          "marker": "separator" if sep else "header", "fields": block[0]})
            i = block[1]
            continue
        if sep in ("reply", "forward"):
            marks.append({"start": i, "body": i + 1, "kind": sep, "marker": "separator", "fields": {}})
            i += 1
            continue
        n = attribution(plain, depths, i)
        if n:
            marks.append({"start": i, "body": i + n, "kind": "reply", "marker": "attribution",
                          "fields": {"from": re.sub(r".*\b(schrieb|wrote).*", "", " ".join(plain[i:i + n])) or "",
                                     "date": " ".join(plain[i:i + n])}})
            i += n
            continue
        i += 1
    # '>' quoting without an attribution line above it
    first = marks[0]["start"] if marks else len(lines)
    for k in range(0, first - 1):
        if depths[k] and depths[k + 1]:
            marks.insert(0, {"start": k, "body": k, "kind": "reply", "marker": "quote", "fields": {}})
            break
    first = marks[0]["start"] if marks else len(lines)
    own = "\n".join(lines[:first]).strip()
    inline, segments = [], []
    for n, mark in enumerate(marks):
        end = marks[n + 1]["start"] if n + 1 < len(marks) else len(lines)
        keep, rest = [], False
        quoted_style = any(depths[mark["body"]:end])    # without any '>' nothing shows where an answer was typed in
        for k in range(mark["body"], end):
            typed = quoted_style and depths[k] == 0 and bool(plain[k].strip())
            rest = typed and _wrapped(lines, depths, k, rest)
            if typed and not rest:
                inline.append(plain[k].strip())         # typed between '>' lines: the sender's own words
            else:
                keep.append(plain[k])
        f = mark["fields"]
        segments.append({"kind": mark["kind"], "marker": mark["marker"], "from": f.get("from", ""), "date": f.get("date", ""),
                         "to": f.get("to", ""), "cc": f.get("cc", ""), "subject": f.get("subject", ""),
                         "text": "\n".join(keep).strip()})
    if inline:
        own = (own + "\n\n" + "\n".join(inline)).strip()
    return {"own": own, "quoted": "\n".join(lines[first:]).strip(), "marker": marks[0]["marker"] if marks else "",
            "segments": segments, "inline": inline}


MONTHS = {"jan": 1, "feb": 2, "mar": 3, "mrz": 3, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
          "okt": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12}


def parse_date(text: str) -> str:
    """YYYY-MM-DD from a quoted date in German or English, or ''."""
    s = fold(text)
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m:
        return m.group(0)
    m = re.search(r"\b(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4}|\d{2})\b", s)
    if m:
        y = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
        return f"{y:04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.search(r"\b(\d{1,2})\.?\s+([a-z]{3})[a-z]*\.?,?\s+(\d{4})\b", s)
    if m and m.group(2) in MONTHS:
        return f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"\b([a-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b", s)
    if m and m.group(1) in MONTHS:
        return f"{m.group(3)}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
    return ""


def conversation_depth(index_hex: str):
    """Reply level from Outlook's conversation index: 22 bytes for the first mail, 5 more per level."""
    n = len(index_hex or "")
    return (n - 44) // 10 if n >= 44 else None


def subject_family(subject: str) -> str:
    m = PREFIX.match(subject or "")
    if not m:
        return "none"
    return "forward" if m.group(1).lower() in FORWARD_PREFIXES else "reply"


def classify(rec: dict, parsed: dict) -> dict:
    """{'role', 'evidence', 'conflict'} from identifiers and body structure; the subject only breaks ties."""
    subject, sender = rec.get("subject", ""), rec.get("from", "")
    family = subject_family(subject)
    evidence, role = [], ""
    segments = parsed["segments"]
    depth = conversation_depth(rec.get("conversation_index", ""))
    has_ids = bool(rec.get("in_reply_to") or rec.get("references"))
    if rec.get("item_type", "mail") != "mail":
        return {"role": "meeting", "evidence": [rec.get("item_type")], "conflict": ""}
    if AUTO_SUBJECT.search(subject):
        return {"role": "auto_reply", "evidence": ["subject wording"], "conflict": ""}
    if NOTIFY_SENDER.search(sender) or NOTIFY_SUBJECT.search(subject):
        return {"role": "notification", "evidence": ["sender" if NOTIFY_SENDER.search(sender) else "subject wording"], "conflict": ""}
    first = segments[0]["kind"] if segments else ""
    if has_ids:
        evidence.append("in_reply_to or references")
    if depth:
        evidence.append(f"conversation depth {depth}")
    if segments:
        evidence.append(f"{len(segments)} earlier mail(s) in the text")
    if first == "forward":
        role = "forward"
        evidence.append("forward marker in the text")
    elif family == "forward" and (segments or not has_ids):
        role = "forward"
        evidence.append("subject prefix")
    elif has_ids or depth or segments:
        role = "reply"
    elif family == "reply" and depth is None:
        role = "reply"                                  # without identifiers the subject is all there is
        evidence.append("subject prefix")
    else:
        role = "new"
    conflict = ""
    if family == "reply" and role == "new":
        conflict = "subject says reply, identifiers and text say new"
    elif family == "reply" and role == "forward":
        conflict = "subject says reply, text says forward"
    elif family == "forward" and role == "reply":
        conflict = "subject says forward, identifiers and text say reply"
    elif family == "none" and role in ("reply", "forward"):
        conflict = f"subject has no prefix, identifiers and text say {role}"
    if role == "forward" and parsed["own"].strip():
        role = "forward_with_comment"
    return {"role": role, "evidence": evidence, "conflict": conflict}


def unknown_shapes(own: str) -> list:
    """Label words of runs of 3+ 'word: value' lines that were not read as a mail header: maybe a
    header format we do not know yet. Only the words before the colon, never a value."""
    shapes, run = [], []
    for line in (own or "").split("\n"):
        m = re.match(r"^[\s*_>]*([^\W\d_][\w .\-]{0,18}?)\s*[:：]\s*\S", line)
        if m:
            run.append(m.group(1).strip().casefold())
            continue
        if len(run) >= 3:
            shapes.append(" / ".join(run[:6]))
        run = []
    if len(run) >= 3:
        shapes.append(" / ".join(run[:6]))
    return shapes


# ── text identity ─────────────────────────────────────────────────────────────

NOISE = re.compile(r"<mailto:[^<>]*>|<https?:[^<>]*>|\[cid:[^\[\]]*\]|\[image[^\[\]]*\]", re.I)
BANNER = re.compile(r"^\s*(\[?extern(al)?\]?|achtung[: ].{0,40}extern.*|caution[: ].{0,40}external.*)\s*$", re.I | re.M)


MAX_SEGMENTS = 200      # earlier mails split out of one body; more are kept together in the last one
MIN_SAME_TEXT = 60      # characters; shorter texts count as the same text only inside one thread
MAX_COMPARE = 3000      # words compared by share_copied, to keep very long mails cheap


def norm_text(text: str) -> str:
    """Text reduced to its words, so a quoted copy and its original compare equal: no '>' prefixes,
    link decorations, banners, line wraps or case."""
    s = NOISE.sub(" ", text or "")
    s = re.sub(r"^(?:\s?>)+ ?", "", s, flags=re.M)
    s = BANNER.sub(" ", s)
    return " ".join(re.findall(r"\w+", fold(s)))


def digest(norm: str) -> str:
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()


def shingles(norm: str) -> set:
    words = norm.split()
    return {zlib.crc32(" ".join(words[i:i + 5]).encode("utf-8")) for i in range(len(words) - 4)}


def overlap(a: set, b: set) -> float:
    """1.0 if one text is contained in the other: a quote may be cut short, or carry inline answers."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def share_copied(a: str, b: str) -> float:
    """Share of the shorter text found in the other, in order, in runs of at least 3 words. Unlike the
    5-word comparison this stays high when lines were typed into a short copy."""
    wa, wb = a.split()[:MAX_COMPARE], b.split()[:MAX_COMPARE]
    if not wa or not wb:
        return 0.0
    run = min(3, len(wa), len(wb))
    blocks = difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_matching_blocks()
    return sum(x.size for x in blocks if x.size >= run) / min(len(wa), len(wb))


def same_sender(quoted_from: str, m: dict) -> bool:
    """Can this quoted sender be the mail's sender? Clients may show only the name, turned around, or nothing."""
    def names(text):
        return set(re.findall(r"[^\W\d_]{2,}", fold(re.sub(r"@[\w.-]+", " ", text or ""))))
    quoted = names(quoted_from)
    return not quoted or bool(quoted & names(f"{m.get('from', '')} {m.get('from_id', '')}"))


# ── main text ─────────────────────────────────────────────────────────────────

def learn_boilerplate(mails: list) -> dict:
    """Lines that recur across a sender's or a domain's mails: signatures and disclaimers, in any
    language. {'sender': {id: lines}, 'domain': {domain: lines}, 'all': lines}."""
    per_sender, per_domain = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    n_sender, n_domain = collections.Counter(), collections.Counter()
    for m in mails:
        who = m.get("from_id") or ""
        domain = who.split("@", 1)[1] if "@" in who else ""
        n_sender[who] += 1
        n_domain[domain] += 1
        for line in {norm_text(l) for l in (m.get("body_new") or "").split("\n")}:
            if len(line) >= 8:
                per_sender[who][line] += 1
                per_domain[domain][line] += 1
    out = {"sender": {}, "domain": {}, "all": set()}
    for who, lines in per_sender.items():
        keep = {l for l, n in lines.items() if n >= 4 and n >= 0.3 * n_sender[who]}
        out["sender"][who] = keep
        out["all"] |= keep
    for domain, lines in per_domain.items():
        if domain:
            keep = {l for l, n in lines.items() if n >= 8 and n >= 0.2 * n_domain[domain]}
            out["domain"][domain] = keep
            out["all"] |= keep
    return out


def main_text(text: str, known=frozenset()) -> str:
    """Own text without the signature: lines known as boilerplate are removed from the end only (never
    from the middle), and a closing phrase cuts what follows if that looks like a signature."""
    lines = (text or "").strip().split("\n")
    # device footers and known boilerplate at the end
    while lines and (not lines[-1].strip() or DEVICE_FOOTER.match(lines[-1]) or norm_text(lines[-1]) in known):
        lines.pop()
    # a closing phrase in the last lines
    for i in range(len(lines) - 1, max(-1, len(lines) - 16), -1):
        if CLOSING.match(lines[i]):
            tail = lines[i + 1:]
            ps = next((k for k, l in enumerate(tail) if POSTSCRIPT.match(l)), None)
            signature = tail if ps is None else tail[:ps]
            if len(signature) <= 12 and all(len(l) <= 70 and not l.rstrip().endswith("?") for l in signature):
                lines = lines[:i] + ([""] + tail[ps:] if ps is not None else [])
            break
    while lines and (not lines[-1].strip() or norm_text(lines[-1]) in known):
        lines.pop()
    result = "\n".join(lines).strip()
    return result or (text or "").strip()


# ── links ─────────────────────────────────────────────────────────────────────

def history_id(key: str, used: set) -> str:
    n, value = 0, f"H-{zlib.crc32(key.encode('utf-8')) & 0xFFFFFFFF:08x}"
    while value in used:
        n += 1
        value = f"H-{zlib.crc32(f'{key}#{n}'.encode('utf-8')) & 0xFFFFFFFF:08x}"
    used.add(value)
    return value


def link_mails(mails: list) -> tuple:
    """Set reply_to_uid / forward_of_uid (+ link_source), quotes, same_text_as, inline_added and body_main
    on every mail. Returns (history records, statistics). Links are tried strongest first:
    in_reply_to, references, conversation_index, then the quoted text. The id of a history record is the
    CRC-32 of its text."""
    def when(m):
        return m.get("sort_key") or m.get("date") or ""

    boiler = learn_boilerplate(mails)
    by_mid = {m["message_id"]: m for m in mails if m.get("message_id")}
    by_index = {m["conversation_index"].lower(): m for m in mails if len(m.get("conversation_index") or "") >= 44}
    by_thread, exact = collections.defaultdict(list), collections.defaultdict(list)
    core, core_sh = {}, {}
    for m in mails:
        who = m.get("from_id") or ""
        known = boiler["sender"].get(who, set()) | boiler["domain"].get(who.split("@", 1)[1] if "@" in who else "", set())
        m["body_main"] = main_text(m.get("body_new", ""), known)
        by_thread[m["thread_id"]].append(m)
        core[m["uid"]] = norm_text(main_text(m.get("body_new", ""), boiler["all"]))
        core_sh[m["uid"]] = shingles(core[m["uid"]])
        if core[m["uid"]]:
            exact[digest(core[m["uid"]])].append(m)

    def new_lines(text: str, original: dict) -> list:
        """Lines of a quoted copy that the original does not have: answers typed into the quote."""
        full = norm_text(original.get("body_new", ""))
        return [l.strip() for l in text.split("\n") if len(norm_text(l).split()) >= 2
                and norm_text(l) not in full and norm_text(l) not in boiler["all"]]

    def fits(text: str, original: dict) -> bool:
        """Dropping a copy must not lose text: with this many new lines it is not a copy with some answers."""
        return len(new_lines(text, original)) <= 0.6 * len([l for l in text.split("\n") if l.strip()])

    def near_day(seg_day: str, c: dict) -> bool:
        return not (seg_day and c.get("date")) or abs(day_number(seg_day) - day_number(c["date"][:10])) <= 1

    def header_fits(seg: dict, seg_day: str, c: dict) -> bool:
        return near_day(seg_day, c) and same_sender(seg.get("from", ""), c)

    def find_original(seg_core: str, seg_sh: set, seg: dict, seg_day: str, m: dict, expected):
        # A short text ("Vielen Dank!") proves nothing outside its own thread.
        earlier = [c for c in exact.get(digest(seg_core), []) if c is not m and when(c) <= when(m)
                   and (len(seg_core) >= MIN_SAME_TEXT or c["thread_id"] == m["thread_id"])]
        if any(c is expected for c in earlier):
            return expected
        if earlier:                                     # a weekly reminder is sent many times: the quoted header decides
            return next((c for c in reversed(earlier) if seg_day and (c.get("date") or "")[:10] == seg_day and same_sender(seg.get("from", ""), c)), None) \
                or next((c for c in reversed(earlier) if header_fits(seg, seg_day, c)), earlier[-1])
        # The identifiers say which mail this part should be, so a looser comparison is enough,
        # provided the quoted header agrees.
        if expected is not None and header_fits(seg, seg_day, expected) and fits(seg["text"], expected) and (
                overlap(seg_sh, core_sh[expected["uid"]]) >= 0.85 or share_copied(seg_core, core[expected["uid"]]) >= 0.6):
            return expected
        best, best_score = None, 0.85
        for c in by_thread[m["thread_id"]]:
            if c is m or when(c) > when(m):
                continue
            if not near_day(seg_day, c):
                continue
            if len(seg_core.split()) > 2 * len(core[c["uid"]].split()):
                continue                       # holds much more than this mail: dropping it would lose text
            score = overlap(seg_sh, core_sh[c["uid"]])
            if score < best_score and same_sender(seg.get("from", ""), c) and not new_lines(seg["text"], c):
                score = share_copied(seg_core, core[c["uid"]])     # same words, only wrapped or cut differently
            if score >= best_score:
                best, best_score = c, score
        return best

    # First all links from identifiers: the chain says which mail each quoted part should be.
    parent_of, source_of = {}, {}
    for m in mails:
        parent, source = None, ""
        if m.get("in_reply_to") in by_mid and by_mid[m["in_reply_to"]] is not m:
            parent, source = by_mid[m["in_reply_to"]], "in_reply_to"
        if parent is None:
            for ref in reversed(m.get("references") or []):
                if ref in by_mid and by_mid[ref] is not m:
                    parent, source = by_mid[ref], "references"
                    break
        index = (m.get("conversation_index") or "").lower()
        if parent is None and len(index) > 44:
            for cut in range(len(index) - 10, 43, -10):
                if index[:cut] in by_index and by_index[index[:cut]] is not m:
                    parent, source = by_index[index[:cut]], "conversation_index"
                    break
        parent_of[m["uid"]], source_of[m["uid"]] = parent, source

    def is_direct(m: dict, parent) -> bool:
        """Do the identifiers name this very mail as the one answered, with nothing lost in between?"""
        if parent is None:
            return False
        refs = m.get("references") or []
        last = m.get("in_reply_to") or (refs[-1] if refs else "")
        if last:
            return last == parent.get("message_id")
        return (m.get("conversation_index") or "").lower()[:-10] == (parent.get("conversation_index") or "").lower()

    def with_text(start):
        """The nearest mail up the chain with own text: a forward without comment has none."""
        seen, p = set(), start
        while p is not None and not core[p["uid"]] and p["uid"] not in seen:
            seen.add(p["uid"])
            p = parent_of.get(p["uid"])
        return p if p is not None and core[p["uid"]] else None

    history, used = {}, set()
    by_core, thread_history = {}, collections.defaultdict(list)
    stats = collections.Counter()
    sources = collections.Counter()
    for m in mails:
        m["reply_to_uid"], m["forward_of_uid"], m["link_source"] = "", "", ""
        m["quotes"], m["inline_added"], m["same_text_as"] = [], [], ""
        parent, source = parent_of[m["uid"]], source_of[m["uid"]]
        # Only a direct parent is expected at the top: otherwise the first quoted part may be a lost mail.
        direct = with_text(parent) if is_direct(m, parent) else None
        expected = direct
        first_target, at_first_text = None, True
        for seg in m.pop("segments", []):
            stats["segments"] += 1
            seg_core = norm_text(main_text(seg["text"], boiler["all"]))
            if not seg_core:
                continue
            seg_sh, seg_day = shingles(seg_core), parse_date(seg.get("date", ""))
            original = find_original(seg_core, seg_sh, seg, seg_day, m, expected)
            is_first, at_first_text = at_first_text, False
            if original is not None:
                stats["segments_matched"] += 1
                if original["uid"] not in m["quotes"]:
                    m["quotes"].append(original["uid"])
                if is_first:
                    first_target = original
                    if (parent is None or original is direct) and fits(seg["text"], original):
                        m["inline_added"] = new_lines(seg["text"], original)
                        stats["inline_answers"] += bool(m["inline_added"])
                expected = with_text(parent_of.get(original["uid"]))
                continue
            core_key = digest(seg_core) if len(seg_core) >= MIN_SAME_TEXT else (m["thread_id"], digest(seg_core))
            rec = by_core.get(core_key)
            if rec is None:
                rec = next((h for h in thread_history[m["thread_id"]]
                            if overlap(seg_sh, h["_sh"]) >= 0.9), None)
            if rec is None:
                hid = history_id(digest(seg_core), used)
                rec = {"id": hid, "from": seg.get("from", ""), "date": seg.get("date", ""),
                       "day": seg_day, "to": seg.get("to", ""), "subject": seg.get("subject", ""), "text": seg["text"],
                       "thread_id": m["thread_id"], "category": m.get("category", ""), "seen_in": [], "_sh": seg_sh}
                history[rec["id"]] = rec
                by_core[core_key] = rec
                thread_history[m["thread_id"]].append(rec)
            if m["uid"] not in rec["seen_in"]:
                rec["seen_in"].append(m["uid"])
            if rec["id"] not in m["quotes"]:
                m["quotes"].append(rec["id"])
            expected = with_text(parent)       # below a lost mail comes the nearest known one
        if parent is None and first_target is not None:
            parent, source = first_target, "quoted_text"
        if parent is not None:
            key = "forward_of_uid" if str(m.get("role", "")).startswith("forward") else "reply_to_uid"
            m[key], m["link_source"] = parent["uid"], source
        sources[source or "none"] += 1
        if (m.get("in_reply_to") or m.get("references")) and parent is None:
            stats["orphans"] += 1
        if not m["inline_added"] and INLINE_HINT.search(m.get("body_new", "")):
            stats["inline_hints"] += 1
    for lst in exact.values():
        first = lst[0]
        if len(core[first["uid"]]) >= MIN_SAME_TEXT:
            for other in lst[1:]:
                if other.get("message_id") != first.get("message_id"):
                    other["same_text_as"] = first["uid"]
                    stats["same_text"] += 1
    for m in mails:
        if m["inline_added"]:
            target = m["reply_to_uid"] or m["forward_of_uid"] or (m["quotes"][0] if m["quotes"] else "")
            m["body_main"] = (m["body_main"] + f"\n\nAnswers written inside the quoted text of [{target}]:\n"
                              + "\n".join(m["inline_added"])).strip()
    for rec in history.values():
        rec.pop("_sh")
    return sorted(history.values(), key=lambda h: (h["day"] or "9999", h["id"])), {"sources": dict(sources), **stats}


def day_number(day: str) -> int:
    """Days since year 0 for a YYYY-MM-DD string (enough to compare two dates)."""
    y, mth, d = int(day[:4]), int(day[5:7]), int(day[8:10])
    return y * 372 + mth * 31 + d
