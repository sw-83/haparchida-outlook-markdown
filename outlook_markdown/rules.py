# SPDX-License-Identifier: MIT
"""The fixed rules: which drawing a sentence names, and what it states about it.

A sentence counts only if every word in it is understood: after the drawing, the revision, the status words and the date are
taken out, nothing but a short list of plain words may be left. One unknown word, and the sentence is left to the reader.
It must also be simple: one verb, and one plan it speaks of ('The old plan is invalid, here is rev C' speaks of two). So a wish, a condition, a report of what somebody said or a sentence about an invoice gives nothing. Missing a statement is
fine, a wrong one is not.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from . import library
from .settings import Register

MAX_SENTENCE = 2000

# ── drawings ──────────────────────────────────────────────────────────────────
_TOKEN = re.compile(r"[^\W_][\w.\-]{2,}[^\W_]")
_REV_TAIL = re.compile(r"[_-](?P<word>rev\.?|index)?[ _-]?(?P<a>[A-Z]{0,2}\d{1,3}|[A-Z])(?![A-Za-z0-9])|[ ]{1,2}\(?(?P<b>(?![FRT][369]0)[A-Z]\d{2})(?![A-Za-z0-9])", re.I)      # F90 is a fire rating
_CODE_TAIL = re.compile(r"[_-](S[0-7]|A\d|B\d|CR)(?![A-Za-z0-9])", re.I)                 # a suitability code or a paper size, not a revision
_FILE_END = re.compile(r"\)?(?:\.(?:pdf|dwg|dxf|dgn|ifc|rvt|nwd|docx?|xlsx?|png|jpe?g|tiff?|zip)(?![A-Za-z0-9]))?", re.I)
_REV_WORD = re.compile(r"\b(?i:rev|revision|index)\b[\s.:#_-]{0,3}([A-Z]{1,2}\d{1,3}|\d{1,3}|(?!I (?!is |ist |sind |are |wurde )[a-z])[A-Z])(?![A-Za-z0-9]|\.\d)")      # not 'the revision I sent'
_OTHER_FILE = re.compile(r"comment|kommentar|anmerk|remark|review|prüf|mark-?up|redline|superseded|ersetzt|ungültig|withdrawn|obsolete|draft|entwurf|"
                         r"vorabzug|(?<![a-z])(?:old|alt)(?![a-z])", re.I)
_PLAIN_REV = re.compile(r"[A-Z]|[PC]\d\d")                # what counts without the word 'rev' and without the register: '_LP5', '_OG1', '_M50' do not
REVISION = re.compile(r"[A-Z]{0,2}\d{1,3}|[A-Z]")
_WORDS = re.compile(r"\w+")


class Finder:
    """Finds drawings in a text: by ID, by the register's file name, or by its title."""

    def __init__(self, register: Register, pattern: str = ""):
        self.register = register
        self.pattern = re.compile(whole(pattern or library.ISO_ID.pattern), re.I)
        self.ids = {cid.casefold(): cid for cid in register.drawings}
        self.files, titles = {}, {}
        for cid, d in register.drawings.items():
            for rev, entry in d["revisions"].items():
                if entry["file"]:
                    self.files.setdefault(entry["file"].casefold(), (cid, rev))
                    self.files.setdefault(entry["file"].rpartition(".")[0].casefold(), (cid, rev))
            words = tuple(_WORDS.findall(d["title"].casefold()))
            if len(words) >= 2 and sum(map(len, words)) >= 8:
                titles.setdefault(words, set()).add(cid)
        self.titles = {words: next(iter(cids)) for words, cids in titles.items() if len(cids) == 1}      # only titles that are unique
        self.lengths = {}                               # first two words -> the lengths of the titles that begin so, the longest first
        for words in self.titles:
            self.lengths.setdefault(words[:2], set()).add(len(words))
        self.lengths = {k: sorted(v, reverse=True) for k, v in self.lengths.items()}

    def hits(self, text: str) -> list:
        """[(start, end, drawing, revision or '', how)] in the order of the text; a hit inside a longer one is left out."""
        found = []

        def add(start, end, cid, how):
            rev, end = self._tail(text, end, cid)
            found.append((start, _FILE_END.match(text, end).end(), cid, rev, how))
        for m in self.pattern.finditer(text):
            add(m.start(), m.end(), self.ids.get(m.group(0).casefold(), m.group(0).upper()), "id")
        for m in _TOKEN.finditer(text) if self.ids else ():
            name = m.group(0).casefold()
            if name in self.files:
                found.append((m.start(), m.end(), *self.files[name], "file name"))
                continue
            base = name if name in self.ids else name.split("_")[0]
            if base in self.ids and m.group(0)[:len(base)].casefold() == base and not re.match(_LONGER, text[m.start() + len(base):]):
                add(m.start(), m.start() + len(base), self.ids[base], "id")
        if text.casefold().strip() in self.files:       # a file name with spaces
            found.append((0, len(text), *self.files[text.casefold().strip()], "file name"))
        if self.titles:
            words = [(w.group(0).casefold(), w.start(), w.end()) for w in _WORDS.finditer(text)]
            for i in range(len(words) - 1):
                options = (tuple(w[0] for w in words[i:i + n]) for n in self.lengths.get((words[i][0], words[i + 1][0]), ()))
                title = next((t for t in options if t in self.titles), None)
                if title:                               # 'Floor plan Level 1' also starts 'Floor plan Level 1 furniture'
                    cid = self.titles[title]
                    end, after = words[i + len(title) - 1][2], words[i + len(title)][0] if i + len(title) < len(words) else ""
                    if not (after in _KINDS or after.isdigit()) or re.match(r"\W*[,;()]", text[end:end + 3]):       # 'ground floor plan east', 'level 1.1': another one
                        add(words[i][1], end, cid, "title")
        found.sort(key=lambda h: (h[0], -h[1], h[4] != "file name", not h[3]))
        out, reach = [], 0
        for h in found:
            if h[1] > reach:
                out.append(h)
                reach = h[1]
        return out

    def find(self, text: str) -> list:
        """[(drawing, revision or '', how)] in the order of the text, each drawing once."""
        out = {}
        for _start, _end, cid, rev, how in self.hits(text):
            if cid not in out or (rev and not out[cid][0]):
                out[cid] = (rev, out[cid][1] if cid in out else how)
        return [(cid, rev, how) for cid, (rev, how) in out.items()]

    def attachment(self, name: str) -> list:
        """As find(); a revision counts only in the name of the drawing file itself, not in 'Comments on ..._P01.docx'."""
        hits = self.hits(name)
        own = len({h[2] for h in hits}) == 1 and hits[0][0] == 0 and self._only_its_name(name[hits[0][1]:], hits[0][2])
        return [(cid, rev if own else "", how) for cid, rev, how in self.find(name)]

    def _only_its_name(self, rest: str, cid: str) -> bool:
        """Is what follows the revision in a file name harmless? '_C_rejected', '_C_RFI 12' and '_C_Fragen' are files about the drawing."""
        own = _HARMLESS | set(_WORDS.findall(self.register.drawings.get(cid, {}).get("title", "").casefold()))
        words = re.findall(r"[^\W_]+", re.sub(r"\.\w{1,5}$", "", rest).casefold())
        return not _OTHER_FILE.search(rest) and all(w in own or re.fullmatch(r"\d+|m\d+|s[0-7]|[ab]\d|cr", w) for w in words)

    def _tail(self, text: str, end: int, cid: str) -> tuple:
        """(revision that follows the name, where it ends)."""
        known = {r.casefold() for r in self.register.drawings.get(cid, {}).get("revisions", {})}
        while (code := _CODE_TAIL.match(text, end)) and code.group(1).casefold() not in known:
            end = code.end()
        m = _REV_TAIL.match(text, end)
        if not m:
            return "", end
        rev = self.register.revision(cid, m["a"] or m["b"])
        if not m["word"] and rev.casefold() not in known:
            if rev.isdigit() or (m["a"] or "").islower():       # '_01' may be a copy, '_x' anything
                return "", m.end()
            if not _PLAIN_REV.fullmatch(rev):
                return "", end
        return rev, m.end()


# 'A-101.5' and 'A-101/2' are other drawings than A-101; 'A-101.pdf' and 'A-101/A-102' are not longer numbers
_LONGER = r"(?:\.(?:\d|[A-Za-z](?![A-Za-z0-9]))|/(?:\d|[A-Za-z](?![A-Za-z0-9-])))"


def whole(pattern: str) -> str:
    """A pattern for IDs that does not match inside a longer name."""
    return rf"(?<![A-Z0-9-])(?:{pattern})(?![A-Z0-9-]|{_LONGER})"


# ── sentences ─────────────────────────────────────────────────────────────────
_BREAK = re.compile(r"(?<=[.!?]) (?=[A-ZÄÖÜ0-9\"'(\[])")
_SHORT = re.compile(r"(?:\b(?:rev|nr|no|ca|bzw|z\.\s?b|d\.\s?h|dr|prof|mr|mrs|ms|fr|hr|str|abs|abt|inkl|evtl|ggf|vgl|gem|lt|dipl|ing|arch|e\.g|i\.e|st|tel|"
                    r"acc|approx|etc|incl|resp|sog|max|min|u\.\s?a|vorauss|voraussichtl|vermutl|mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun|mo|di|mi|do|sa|"
                    r"jan|feb|febr|apr|jun|jul|aug|sept?|oct|okt|nov|dec|dez)|(?<!\d)\d{1,2})\.$", re.I)
_BULLET = re.compile(r"(?:[-*•–>|#☐☑☒✓✗]|\[[ xX]?\]|\d{1,2}[.)]\s)")
_BOX = re.compile(r"[☐☑☒✓✔✗✘]|\[[ xX]?\]")
_NAME = r"(?:[ ](?:all|everyone|team|both|together|zusammen|alle|beide|miteinander|und|and|&|(?-i:[A-ZÄÖÜ][\w.'’-]*)))"
_ALONE = re.compile(rf"(?:(?:hi|hello|hey|hallo|moin|servus|dear|liebe[rs]?|sehr geehrte[rs]?|guten (?:tag|morgen|abend)|good (?:morning|afternoon|evening)){_NAME}{{0,6}}"
                    rf"|(?:(?:best|kind|warm|many|viele|beste|liebe|schöne|freundliche) )?(?:regards|greetings|thanks|grüße|grüsse|danke){_NAME}{{0,4}}"
                    r"|(?-i:[A-ZÄÖÜ][\w.'’-]*(?: [A-ZÄÖÜ][\w.'’-]+)?)(?=,)|mit freundlichen grü(?:ß|ss)en|mfg|vg|cheers)[,!.:]?$", re.I)
_PRIVATE = re.compile("[\ue000-\ue00f]")
_LIMITS = re.compile(      # 'Rev C is approved. Except for the stairs.': the next sentence takes something back
    r"\W*(?:(?:and|und|but|aber)\s)?(?:allerdings|jedoch|aber|doch|nur|lediglich|außer|ausser|ausgenommen|mit ausnahme|einschränk\w*|ausnahmen?|sofern|vorausgesetzt|"
    r"vorbehaltlich|(?:das|dies|dieses|diese freigabe|die freigabe) gilt|but|however|although|though|only|except\w*|excluding|apart from|with the exception|unless|provided|"
    r"subject to|(?:this|that|it|the approval|the release) (?:only )?(?:applies|is valid|is limited|does not|excludes)|"
    r"not|no|nicht|nein|kein\w*|without|ohne|pending|until|bis|or|oder)\b", re.I)
_TAKES_BACK = re.compile(      # the same in a short sentence, wherever the word stands: 'Stairs excluded.', 'Please disregard.'
    r"\b(?:only|nur|excluded|ausgenommen|ausgeschlossen|draft|entwurf|provisional|preliminary|vorläufig\w*|sorry|oops|entschuldigung|mistake|error|wrong|irrtum|"
    r"versehen|fehler|falsch|disregard|ignor\w*|cancel\w*|withdrawn|stornier\w*|zurückgezogen|hinfällig|correction|korrektur|until further notice|bis auf weiteres)\b", re.I)


def parts(text: str) -> list:
    """[(sentence, can it stand alone?)]. Lines wrapped by a mail program are read as one sentence.

    Not alone: what stands below a heading or a line that ends with a colon ('To do until Friday:'), a line that goes on in a list
    or in small letters below ('... is approved' and then 'only for tender'), table rows, boxes to tick, quoted lines, struck words,
    text whose beginning was cut off, and what the next sentence limits ('Except for the stairs.'). They are shown to the reader but never taken as a statement."""
    chunks, before, gap, heading = [], "", True, False              # a chunk: [lines, alone, a point of a list, does its last sentence go on below]
    for line in text.split("\n"):
        line = " ".join(line.split())
        if not line:
            gap = True
            continue
        bullet, polite = bool(_BULLET.match(line)), bool(_ALONE.match(line))
        if chunks and not gap and not bullet and before[-1] not in ".!?:" and not polite and not _ALONE.match(before):
            chunks[-1][0].append(line)
        else:
            last = chunks[-1] if chunks else [[], True, False, False]
            ended = not before or before[-1] in ".!?" or bool(_ALONE.match(before))
            if not ended and not (bullet and last[2]) and not polite and (bullet or line[0].islower() or line[0] == "("):
                last[3] = True
            if last[2] and not bullet and gap:
                heading, ended = False, True                        # the list below the heading is over
            heading = heading or (not ended and before[-1] == ":")
            alone = last[1] if bullet and last[2] else ended and not heading
            chunks.append([[line], alone and line[0] not in ">|", bullet, False])
        before, gap = line, False
    out = []
    for lines, alone, _bullet, goes_on in chunks:
        current = []
        pieces = _BREAK.split(" ".join(lines))
        for n, piece in enumerate(pieces):
            current.append(piece)
            if n == len(pieces) - 1 or not _SHORT.search(piece[-18:]):
                sentence = " ".join(current)
                out.append((sentence, alone and len(sentence) <= MAX_SENTENCE and "~~" not in sentence and sentence[-1] != ":"
                            and not (goes_on and n == len(pieces) - 1) and not _BOX.search(sentence) and not _PRIVATE.search(sentence)))
                current = []
    return [(sentence, alone and not (n + 1 < len(out) and _limited(out[n + 1][0]))) for n, (sentence, alone) in enumerate(out)]


def _limited(following: str) -> bool:
    """Does this sentence take back or limit the one before it?"""
    rest = _POLITE.sub(" ", following)                      # 'No comments.' takes nothing back
    return bool(_LIMITS.match(rest) or (len(rest.split()) <= 8 and _TAKES_BACK.search(rest)))


def sentences(text: str) -> list:
    return [sentence for sentence, _alone in parts(text)]


# ── dates ─────────────────────────────────────────────────────────────────────
_MONTHS = {name: i for i, names in enumerate((
    "january januar jan", "february februar feb", "march märz maerz mar mär", "april apr", "may mai", "june juni jun", "july juli jul",
    "august aug", "september sep sept", "october oktober oct okt", "november nov", "december dezember dec dez"), 1) for name in names.split()}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DAYS = r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)"
_DATE = (rf"(?:(?P<y1>\d{{4}})-(?P<m1>\d\d)-(?P<d1>\d\d)(?!\d)|(?P<d2>\d{{1,2}})\.\s?(?P<m2>\d{{1,2}})\.(?:\s?(?P<y2>\d{{4}}|\d\d)(?!\d))?"
         rf"|(?P<d3>\d{{1,2}})(?:\.|st|nd|rd|th)?\s?(?P<n3>{_MONTH})\b\.?(?:\s(?P<y3>\d{{4}}))?"
         rf"|(?P<n4>{_MONTH})\s(?P<d4>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s(?P<y4>\d{{4}}))?)")
_BEFORE = rf"\s(?:the\s|dem\s|den\s)?(?:{_DAYS},?\s(?:the\s|dem\s|den\s)?)?"
_FROM = re.compile(r"\b(?:(?P<valid>gültig|valid|effective|in force)\s)?(?:ab|mit wirkung (?:vom|zum)|zum|(?P<bare>from|as of)|as from|with effect from|starting(?: from| on)?"
                   r"|(?<=effective)|(?<=valid))" + _BEFORE.replace(r"\s", r"\s?", 1) + _DATE, re.I)
_ON = re.compile(r"\b(?:on|am|vom|of|dated)" + _BEFORE + _DATE, re.I)


def _fold(word: str) -> str:
    return unicodedata.normalize("NFC", word).replace("İ", "i").replace("ı", "i").casefold()


def _day(m, sent: str) -> str:
    """The date of a match as YYYY-MM-DD, '' if there is none. A date without a year is the one nearest to the mail, and unclear
    if that is months away: 'ab 2.10.' in a mail of March may be last or next October."""
    g = m.groupdict()
    n = next(i for i in "1234" if g[f"d{i}"])
    year, month = g[f"y{n}"], g.get(f"m{n}") or _MONTHS.get(_fold(g[f"n{n}"]))
    if month is None or (not year and not sent):
        return ""
    mail, options = date.fromisoformat(sent[:10]) if sent else None, []
    for y in [int(year) + (2000 if len(year) == 2 else 0)] if year else [mail.year - 1, mail.year, mail.year + 1]:
        try:
            options.append(date(y, int(month), int(g[f"d{n}"])))
        except ValueError:
            continue
    options = [d for d in options if 1990 <= d.year <= 2100 and (year or abs(d - mail) <= timedelta(days=120))]
    return options[0].isoformat() if options else ""


def plain(sentence: str) -> str:
    return unicodedata.normalize("NFC", " ".join(sentence.split()))


# ── statements ────────────────────────────────────────────────────────────────
_PARTY = (r"(?:client|owner|architect|engineer|structural engineer|checking engineer|checker|authority|bauherr(?:n|in|schaft)?|auftraggeber[ns]?|"
          r"prüfer[ns]?|prüfingenieur[s]?|statiker[ns]?|tragwerksplaner[ns]?|architekt(?:en|in)?|behörde|bauamt)")
_POLITE = re.compile(
    r"\b(?:(?:please|kindly) (?:find|see|note|be (?:informed|advised|aware))(?:,? that)?|bitte (?:finden sie|beachten(?: sie)?|nehmen sie zur kenntnis)(?:,? dass)?|"
    r"mit der bitte um (?:prüfung|freigabe|durchsicht|stellungnahme|rückmeldung|kenntnisnahme)|"
    r"(?:ohne|keine|without|no)(?: any| further| weitere)? (?:anmerkungen|einwände|bemerkungen|remarks|comments|objections)|"
    r"thank you|many thanks|vielen dank|hallo zusammen|hello all)(?!\w)", re.I)
_TO_KNOW = re.compile(r"\b(?:for (?:your )?(?:information|info|reference|records)|zur (?:kenntnis|information|info)|zu ihrer (?:kenntnis|information))(?!\w)", re.I)
_WHO = re.compile(
    rf"\b(?:(?:by|von|vom|durch) (?:(?:the|our|den|dem|der|die|unserem|unseren) )?{_PARTY}|"
    rf"(?:the|our|der|die|das|unser|unsere) {_PARTY}(?= (?:has|have|hat|haben)\b| \ue002))(?!\w)", re.I)
_SUITABILITY = re.compile(r"(?:\b(?:with|mit) )?\b(?:suitability(?: code)?|eignung(?:scode|sstatus)?|status(?:[- ]?code)?)\s?[:=]?\s?(S[0-7]|A[1-9]\d?|B[1-9]\d?|CR)\b", re.I)
_VALID = re.compile(r"\b(?:current|valid|in force|(?:aktuell|gültig)(?:e[rsnm]?)?)\b", re.I)
_ISSUED = re.compile(r"\b(?:attached|enclosed|herewith|issued|sent|uploaded|anbei|beigefügt(?:e[rsnm]?)?|im anhang|liegt bei|liegen bei|versendet|verschickt|übermittelt|"
                     r"hochgeladen|gesendet|geschickt)\b|\b(?:new|neue[rnms]?) (?=\ue001)", re.I)
_PASSIVE = re.compile(r"(?:\b(?:ist|sind|wurden?|is|are|was|were|been)\b(?: (?:damit|hiermit|nun|jetzt|now|hereby))? \ue006)|\ue006 (?:worden )?(?:ist|sind|wurden?)\b", re.I)
_PIECE = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*|\S")
_ASKED = re.compile(r"(?:^(?:(?:und|and|so|also) )?|[,:;–-] (?:(?:und|and) )?)(?:is|are|was|were|has|have|ist|sind|hat|habt|haben|wurden?)\s"
                    r"(?:it|this|that|the|there|das|der|die|es|dies\w*|index|rev\w*|he|she|er|sie|ihr)\b", re.I)           # 'Rev C, is it approved'
_PAST = re.compile(r"\b(?:was|were|war|waren)\s(?:an?|the|our|eine?|der|die|das|only|still|under|in|for|zur|gültig|valid|current)\b", re.I)
_ASKS = {"is", "are", "was", "were", "has", "have", "had", "do", "does", "did", "ist", "sind", "war", "waren", "wurde", "wurden", "hat", "haben", "habe", "habt"}
_PLAN = {"plan", "plans", "planes", "pläne", "drawing", "drawings", "sheet", "sheets", "zeichnung", "zeichnungen", "blatt", "planstand", "revision", "index", "rev"}
_KNOWN = _PLAN | set(
    "the this these both an a and is are was were has have been hereby now already we i it its version here today yesterday also of "
    "der die das den dem des dieser diese dieses diesen dieser beide beiden und sowie ist sind wurde wurden worden hat haben habe wir ich hiermit damit nun "
    "jetzt bereits schon heute gestern fassung stand ein eine einen hier auch".split())
_KINDS = set("ground floor level basement roof section elevation detail layout site grundriss grundrisses grundrisse schnitt schnittes ansicht details lageplan lageplans "
             "dachaufsicht erdgeschoss obergeschoss untergeschoss geschoss ebene eg og ug north south east west nord süd ost".split())
_HARMLESS = _PLAN | _KINDS | {"copy", "kopie", "print", "scan", "final", "signed", "stamped"}
_REFER = _PLAN | {"version", "fassung", "stand"}
_VERBS = {"is", "are", "was", "were", "has", "have", "ist", "sind", "wurde", "wurden", "hat", "haben", "habe"}
_ARTICLES = {"the", "this", "these", "a", "an", "our", "its", "der", "die", "das", "den", "dem", "des", "dieser", "diese", "dieses", "diesen", "ein", "eine", "einen"}
_SOFT = {"hereby", "now", "already", "hiermit", "damit", "nun", "jetzt", "bereits", "schon", "also", "auch", "today", "yesterday", "heute", "gestern", "been", "both", "beide"}
_AND = {"and", "und", "sowie"}
_OTHER_PLAN = re.compile(r"\b(?:\w*(?:grundri(?:ss|ß)\w*|schnitte?s?|ansicht(?:en)?)|\w{3,}pl[aä]n(?:e[ns]?|s)?|dachaufsicht|sections?|elevations?"
                         r"|(?:[\w-]{1,60} )(?:floor )?plans?|(?:plans?|drawings?|sheets?|zeichnung|blatt) (?:(?-i:[A-Z]{1,4})[-. ]?)?\d{1,4}|(?-i:[A-Z])\s?[-–]\s?(?-i:[A-Z])"
                         r"|(?-i:[A-Z]{1,4})-\d{2,5})\b", re.I)
_OTHER_DOCUMENT = re.compile(r"\b(?:\w*(?:listen?|verzeichnis(?:se)?|modelle?|berichte?|gutachten|protokolle?|leistungsbeschreibung|rechnung|vertrag)|schedules?|lists?|models?|"
                             r"reports?|specifications?|minutes|calculations?|invoices?|contracts?)\b", re.I)
_KIND_GROUPS = [re.compile(p, re.I) for p in (          # a section of the ground floor is not the ground floor plan
    r"\b(?:floor|ground|level|storey|roof|basement|site) plans?\b|grundri|lageplan|dachaufsicht", r"\bsections?\b|schnitt", r"\belevations?\b|ansicht",
    r"\bdetails?\b")]
_AFTER_TITLE = set(     # words that may follow the title of a drawing; another word may belong to the name of another drawing
    "for as with at by to from will can could should must please which that but not needs need shows dated gets go goes comes came he she they you me us them then so if when before "
    "after until because since again once there his her their some more für als mit am im an bei bis zum zur vom wird werden kann können soll sollte muss bitte nicht noch aber "
    "welche welcher dass wenn ob sich er sie es uns ihnen ihr man mehr wieder sonst danach davon dazu".split())
_ANY_PLAN = _PLAN | _ARTICLES | set(
    "we i you they to new newest current latest last old attached enclosed approved revised updated your my all each every that and or in on of for with no any "
    "ground floor level".split()) - {"ground", "floor", "level"}
_MARKS = set(",.:;!()\"'„“”»«-–—*")
_GUARD = re.compile(
    r"\?|n['’]t\b|\b(?:not|never|cannot|no|none|nobody|nothing|neither|nor|hardly|without|yet|pending|await\w*|waiting|once|until|unless|if|when|whether|before|after|as soon as|"
    r"please|kindly|should|must|shall|need(?:s|ed)?|to be|to get|will|would|may|might|can|could|request\w*|expect\w*|plan(?:ned)? to|going to|almost|nearly|partly|partially|"
    r"except|conditional\w*|subject to|in principle|only for|assum\w*|provided|in case|hope\w*|want\w*|like to|let (?:me|us)|make sure|ensure|check (?:that|if)|"
    r"claims?|claimed|alleged\w*|supposed\w*|think\w*|believe\w*|says?|said|told|heard|according|apparently|reportedly|seems?|guess|probably|perhaps|maybe|"
    r"mistake\w*|in error|wrong|false|den(?:y|ies|ied)|doubt\w*|dispute\w*|unsure|reject\w*|refus\w*|declin\w*|revoked|on hold|outstanding|lack(?:s|ing)?|far from|fail(?:s|ed)?|object(?:s|ed)|unlike|instead|deadline|goal|tomorrow|next|(?:an)?other project|last year|gets|"
    r"nicht|kein\w*|nie|niemals|niemand|nirgends|weder|ohne|noch|sobald|falls|wenn|ob|bevor|nachdem|nach der|vor der|solange|bis|erst|bitte|soll\w*|muss|muß|müssen|müsste\w*|"
    r"wird|werden|würde\w*|wäre\w*|hätte\w*|sei|darf|dürfte\w*|möcht\w*|kann|können|könnte\w*|"
    r"angeblich|behauptet|sagt\w*|gehört|laut|soweit|meines wissens|glaube\w*|denke\w*|anscheinend|vermutlich|wohl|vielleicht|hoff\w*|"
    r"erwarte\w*|rechnen mit|voraussichtlich|vorausgesetzt|sofern|geplant|teilweise|fast|außer|ausser|bedingt|vorbehalt\w*|auflagen|nur für|versehentlich|irrtümlich|"
    r"abgelehnt|lehnt|ablehn\w*|zurückgewiesen|widerrufen|gesperrt|mitnichten|alles andere als|(?:an)?statt|morgen|nächste[rnsm]?|frist|ziel)\b", re.I)


class Reader:
    """The fixed rules of one project."""

    def __init__(self, settings: dict, finder: Finder):
        self.settings, self.finder = settings, finder
        self.words = {_fold(w): status for status, words in settings["status_words"].items() for w in words}
        self.status = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in sorted(self.words, key=len, reverse=True)) + r")(?!\w)", re.I) \
            if self.words else re.compile(r"(?!)")

    def statuses_in(self, sentence: str) -> set:
        return {self.words[w] for w in (_fold(m.group(0)) for m in self.status.finditer(plain(sentence))) if w in self.words}

    def is_fact(self, sentence: str) -> bool:
        """For sentences the fixed rules do not understand: False for negations, questions, requests, conditions, plans and hearsay."""
        if len(sentence) > MAX_SENTENCE:
            return False
        text = plain(sentence)
        return not (_GUARD.search(_TO_KNOW.sub(" ", _POLITE.sub(" ", self.status.sub(" ", text)))) or _ASKED.search(text) or _PAST.search(text))

    def names_another(self, text: str, cid: str) -> bool:
        """Does a mail about one drawing also speak of another plan? Then 'rev C is approved' may be about that one."""
        rest, at, title = [], 0, self.finder.register.drawings.get(cid, {}).get("title", "")
        for start, end, _cid, _rev, how in self.finder.hits(text):
            rest, at = [*rest, text[at:start]], end
            after = re.match(r"[ ]([^\W\d_]+)", text[end:end + 80]) if how == "title" else None
            if after and not self._may_follow(after.group(1)):      # 'Floor plan level 1 ventilation'
                return True
        if any(not set(_WORDS.findall(m.group(0).casefold())) <= set(_WORDS.findall(title.casefold())) for m in _OTHER_DOCUMENT.finditer(" ".join([*rest, text[at:]]))):
            return True
        kinds = {n for n, kind in enumerate(_KIND_GROUPS) if kind.search(title)}
        if kinds and any({n for n, kind in enumerate(_KIND_GROUPS) if kind.search(m.group(0))} - kinds for m in _OTHER_PLAN.finditer(" ".join([*rest, text[at:]]))):
            return True
        own = set(_WORDS.findall(title.casefold())) | _ANY_PLAN
        return any(set(_WORDS.findall(m.group(0).casefold())) - own for m in _OTHER_PLAN.finditer(" \ue000 ".join([*rest, text[at:]])))

    def _may_follow(self, word: str) -> bool:
        word = _fold(word)
        return word in _AFTER_TITLE or word in _KNOWN or word in _ANY_PLAN or any(word in w.split() for w in self.words) or bool(
            _VALID.fullmatch(word) or _ISSUED.fullmatch(word) or _POLITE.match(word))

    def _start(self, text: str):
        """The match of 'valid from 1 April'. A bare 'from' or 'as of' starts something only after a status or at the beginning:
        'rev C from 2 March' tells how old the plan is."""
        for m in _FROM.finditer(text):
            before = text[max(0, m.start() - 80):m.start()].rstrip()
            if not m["bare"] or m["valid"] or not before or before[-1] in ",;:" or re.search(r"\b(?:current|valid|in force|effective|applies|gültig|gilt)$", before, re.I) \
                    or any(h.end() == len(before) for h in self.status.finditer(before)):
                return m
        return None

    def in_time(self, sentence: str, sent: str) -> tuple:
        """(may this reading of the model count?, the day it applies from). A start date must stand beside what it is about."""
        sentence = plain(sentence)
        later = self._start(sentence)
        if later:
            clause = _clause(sentence, later.start())
            about = self.status.search(clause) or _VALID.search(clause) or _REV_WORD.search(clause) or re.search(r"\bgilt\b|\bapplies\b", clause, re.I)
            return bool(about and _day(later, sent)), _day(later, sent)
        on = _ON.search(sentence) or _FROM.search(sentence)
        return not on or "" < _day(on, sent) <= sent[:10], ""

    def read(self, sentence: str, only: list, sent: str, subject: bool = False) -> list:
        """The statements of one sentence. `only`: [(drawing, '', how)] if the mail or its conversation is about one drawing.
        A subject needs no verb; in the text 'Rev C approved' may be a point on a list of wishes."""
        if len(sentence) > MAX_SENTENCE:
            return []
        quote, text = " ".join(sentence.split()), re.sub(r"^(?:[-*•–]|\d{1,2}[.)])\s", "", plain(sentence))
        found, masked, at = [], [], 0
        for start, end, cid, rev, how in self.finder.hits(text):
            masked += [text[at:start], " \ue000 "]
            at = end
            found.append([cid, rev, how])
        text = "".join([*masked, text[at:]])
        status, names = set(), []

        def mark(sign, keep=None):
            def put(m):
                if keep is not None:
                    keep.append(m)
                return f" {sign} "
            return put
        starts, days, codes = [], [], []
        since = self._start(text)
        if since:
            starts, text = [since], f"{text[:since.start()]} \ue004 {text[since.end():]}"
        text = _FROM.sub(mark("\ue004", days), text)
        text = _ON.sub(mark("\ue004", days), text)
        text = _SUITABILITY.sub(mark("\ue003", codes), text)

        def state(m):
            word = _fold(m.group(0))
            status.add(self.words.get(word, ""))
            return " \ue006 " if word in ("ersetzt", "superseded", "replaced") else " \ue002 "
        text = self.status.sub(state, text)
        text = " ".join(_REV_WORD.sub(mark("\ue001", names), text).split())
        if "\ue006" in text and not _PASSIVE.search(text):                  # 'Index C ersetzt den alten Plan': which one is out of date?
            return []
        if not status:                                  # 'released for information' is no approval: then the words stay and nothing is read
            text = _TO_KNOW.sub(" ", text)
        text = " ".join(_WHO.sub(" \ue007 ", _POLITE.sub(" ", text)).split())
        issued, valid = _ISSUED.search(text), _VALID.search(text) or any(m["valid"] for m in starts)
        text = _VALID.sub(" \ue008 ", _ISSUED.sub(" \ue005 ", text))
        words = _PIECE.findall(text)
        if not self._understood(words, found, only) or not _simple(words, subject) or not _not_past(words, status) or len(status) > 1 or "" in status or len(starts) + len(days) > 1 or len(codes) > 1:
            return []
        drawings = self._revisions(words, found, [m.group(1) for m in names], only)
        since = _day(starts[0], sent) if starts else ""
        if (starts and not since) or (days and not "" < _day(days[0], sent) <= sent[:10]):
            return []
        out, says = [], next(iter(status), "")
        for cid, rev, how in drawings:
            base = {"container": cid, "found_by": how, "revision": rev, "quote": quote, "applies_from": since, "read_by": "rule"}
            if rev and says != "archived" and (says or issued or valid):
                out.append({**base, "key": "revision", "value": rev})
            if says:
                out.append({**base, "key": "status", "value": says})
            if codes:
                out.append({**base, "key": "suitability", "value": codes[0].group(1).upper()})
        return out

    def _understood(self, words: list, found: list, only: list) -> bool:
        """Is every word known, is it no question, and is it about a drawing?"""
        first = next((w for w in words if w not in _MARKS), "")
        if first.casefold() in _ASKS:
            return False
        if not found and (len(only) != 1 or not any(w == "\ue001" or w.casefold() in _PLAN for w in words)):
            return False                                # 'The invoice is approved' in a mail about one drawing
        own = {w.casefold() for cid in {c for c, _r, _h in found or only} for w in _PIECE.findall(self.finder.register.drawings.get(cid, {}).get("title", ""))}
        kinds = set() if any(h == "title" for _c, _r, h in found) else _KINDS & own if own or not found else _KINDS     # 'section of the ground floor plan'
        numbers = {w for w in own if w.isdigit()}
        return all(w in _MARKS or "\ue000" <= w <= "\ue008" or w == "I" or (
            w.casefold() in _KNOWN and not (len(w) == 1 and w.isupper())) or w.casefold() in kinds or w in numbers
            or (w == "in" and words[n + 1:n + 2] == ["\ue001"]) or (w.casefold() in ("vom", "von", "of") and "\ue000" in words[n + 1:n + 3])
            for n, w in enumerate(words))

    def _revisions(self, words: list, found: list, names: list, only: list) -> list:
        """[(drawing, revision, how)], or nothing if it is not clear which revision belongs to which drawing."""
        drawings, free, at, seen, near = [list(f) for f in found] or [list(only[0])], [], -1, iter(names), False
        between = []
        for w in words:
            if w == "\ue000":
                if at >= 0 and found[at][0] != found[at + 1][0] and not ({"and", "und", "sowie"} & set(between) and all(
                        b in _MARKS or b in _KINDS or b in ("and", "und", "sowie", "the", "der", "die", "das", "den", "dem", "\ue001", "in") for b in between)):
                    return []                           # two drawings count only as 'A and B are approved'
                at, near, between = at + 1, True, []
            elif w == "\ue001":
                rev = next(seen)
                if near and not drawings[at][1]:
                    drawings[at][1] = self.finder.register.revision(drawings[at][0], rev)
                else:
                    free.append(rev)
                near = False
                between.append(w)
            else:
                near = near and (w in _MARKS or w == "in" or w.casefold() in _KINDS | {"plan"})
                between.append(w.casefold())
        if free:
            named = {(cid, self.finder.register.revision(cid, r)) for cid, _rev, _how in drawings for r in free}
            if len(set(free)) > 1 or any(rev and (cid, rev) not in named for cid, rev, _how in drawings) or len({d[0] for d in drawings}) > 1:
                return []
            for d in drawings:
                d[1] = d[1] or self.finder.register.revision(d[0], free[0])
        once = {}
        for cid, rev, how in drawings:
            if once.setdefault(cid, (rev, how))[0] != rev:
                if once[cid][0] and rev:
                    return []                           # one drawing in two revisions
                once[cid] = (once[cid][0] or rev, once[cid][1])
        return [(cid, rev, how) for cid, (rev, how) in once.items()]


def _simple(words: list, subject: bool) -> bool:
    """One verb and one plan: 'Index C liegt bei, freigegeben wurde die Fassung vom 2. März' has one verb, but two plans."""
    low = [w.casefold() for w in words]
    verbs = sum(w in _VERBS for w in low)
    if verbs > 1 or (not verbs and not subject and not {"\ue005", "\ue008"} & set(words)):
        return False
    for n, w in enumerate(low):                         # 'Rev C, is it approved', 'Und ist Index C freigegeben'
        if w in _VERBS and (n == 0 or low[n - 1] in _MARKS | _AND) and not set(low[n + 1:n + 2]) & (_SOFT | {"\ue002", "\ue005", "\ue006", "\ue008"}):
            return False
    begun = inside = comma = has_rev = False
    pieces = [False]                                    # joined by 'and': does each name a drawing?
    for w in low:
        if w in _REFER or w in ("\ue000", "\ue001"):
            if (begun and not inside) or (comma and (has_rev or w != "\ue001") and not (w == "\ue000" and pieces[-1])):
                return False
            begun, inside, comma, has_rev = True, True, False, has_rev or w == "\ue001"
            pieces[-1] |= w == "\ue000"
        elif inside:
            if w in _AND:
                pieces.append(False)
                has_rev = comma = False
            elif w in ",(–—-":
                comma = True
            elif w in _ARTICLES:
                inside = not comma
            elif not (w in _MARKS - {":", ";", "!"} or w in _KINDS or w.isdigit() or w in ("in", "of", "von", "vom")):
                inside = False
                if len(pieces) > 1 and not pieces[-1]:  # 'and' led to something else
                    return False
    return len(pieces) == 1 or all(pieces)


def _not_past(words: list, status: set) -> bool:
    """'Rev C was approved' still holds. 'Rev C was a draft' and 'rev B was valid' do not."""
    for n, w in enumerate(words):
        if w.casefold() in ("was", "were", "been") and (w != "been" or words[n + 1:n + 2] != ["\ue002"] or status != {"published"}):
            after = next((x for x in words[n + 1:] if x.casefold() not in _SOFT), "")
            if not (after == "\ue006" or (after == "\ue002" and status <= {"published", "archived"}) or after == "\ue005"):
                return False
    return True


def _clause(sentence: str, at: int) -> str:
    """The part of a sentence between commas or semicolons that holds position `at`."""
    start = max(sentence.rfind(c, 0, at) for c in ",;") + 1
    ends = [e for e in (sentence.find(c, at) for c in ",;") if e >= 0]
    return sentence[start:min(ends, default=len(sentence))]
