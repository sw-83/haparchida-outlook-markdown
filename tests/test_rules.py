# SPDX-License-Identifier: MIT
"""The fixed rules: what is read from a sentence, and above all what is not. All sentences are invented."""
import time
import unittest
from pathlib import Path

from outlook_markdown import rules, settings

from .test_briefs import OTHER, SHEET, registry
from .test_convert import Case

TRAPS = Path(__file__).parent / "data" / "left_to_people.txt"


def says(text, sent="2026-03-10T09:00:00Z", register=None, only=((SHEET, "", "conversation"),)):
    """What the rules read in a mail about one drawing: {(key, value)}"""
    return {(key, value) for _cid, key, value, _rev in facts(text, sent, register, only)}


def facts(text, sent="2026-03-10T09:00:00Z", register=None, only=((SHEET, "", "conversation"),)):
    reader = rules.Reader(settings.defaults(), rules.Finder(register or settings.Register()))
    return {(s["container"], s["key"], s["value"], s["revision"]) for sentence, alone in rules.parts(text) if alone for s in reader.read(sentence, list(only), sent)}


def start(text, sent):
    """The day a statement starts to apply."""
    reader = rules.Reader(settings.defaults(), rules.Finder(settings.Register()))
    m = reader._start(rules.plain(text))
    return rules._day(m, sent) if m else ""


class Sentences(unittest.TestCase):
    def test_clear_sentences(self):
        for text, want in {
            "Rev C is approved for construction.": {("status", "published"), ("revision", "C")},
            "Index C ist zur Ausführung freigegeben.": {("status", "published"), ("revision", "C")},
            "Anbei der Plan, Index B, zur Prüfung.": {("status", "shared"), ("revision", "B")},
            "Please find attached revision P02 for review.": {("status", "shared"), ("revision", "P02")},
            "Revision B is superseded.": {("status", "archived")},
            "Der Plan ist ungültig.": {("status", "archived")},
            "The sheet is approved.": {("status", "published")},
            "Anbei der Vorabzug des Plans, Index A.": {("status", "wip"), ("revision", "A")},
            "Issued with suitability code S2, revision P03.": {("suitability", "S2"), ("revision", "P03")},
            "Please note: rev C is approved.": {("status", "published"), ("revision", "C")},
            "Please be informed that rev C has been released.": {("status", "published"), ("revision", "C")},
            "Kindly find enclosed revision B.": {("revision", "B")},
            "Bitte beachten Sie: Index C ist freigegeben.": {("status", "published"), ("revision", "C")},
            "Bitte nehmen Sie zur Kenntnis, dass Index B ersetzt ist.": {("status", "archived")},
            "Anbei Index C mit der Bitte um Prüfung, zur Prüfung.": {("status", "shared"), ("revision", "C")},
            "The plan is released without remarks.": {("status", "published")},
            "The client has approved rev C.": {("status", "published"), ("revision", "C")},
            "Index C wurde vom Bauherrn freigegeben.": {("status", "published"), ("revision", "C")},
            "Rev C was approved on 9 March.": {("status", "published"), ("revision", "C")},
            "Gültig ab 1. April ist Index C.": {("revision", "C")},
            "Released.": set(),
            "Rev C is under review.": {("status", "shared"), ("revision", "C")},
            "The door moved by 10 cm in revision C.": set(),
            "Thank you for the drawing.": set(),
        }.items():
            with self.subTest(text):
                self.assertEqual(says(text), want)

    def test_unclear_sentences_are_left_to_people(self):
        for text in ("Rev C is not approved.", "Rev C isn't approved yet.", "Is rev C approved?", "Please approve: approved for construction or not.",
                     "Rev C will be approved next week.", "Once rev C is approved, we start.", "Rev C should be released.", "We are waiting: rev C released?",
                     "Index C ist noch nicht freigegeben.", "Index C wird am Montag freigegeben.", "Sobald Index C freigegeben ist, beginnen wir.",
                     "Bitte Index C prüfen, dann genehmigt.", "Index C ist teilweise freigegeben.", "Wann ist der Plan freigegeben?",
                     "Rev B is superseded, rev C is approved.", "A is approved.", "Approval of rev C is expected.", "Rev C can be approved.", "Please see if rev C is approved.",
                     "Please note that rev C is not approved.", "Please mark rev C as approved.",
                     "The contractor claims rev C is approved.", "Angeblich ist Index C freigegeben.", "Released without approval of the client."):
            with self.subTest(text):
                self.assertEqual(says(text), set())

    def test_a_verb_is_needed_except_in_a_subject(self):
        reader = rules.Reader(settings.defaults(), rules.Finder(settings.Register()))
        for text in (f"{SHEET} rev C approved", f"{SHEET} rev C: freigegeben", f"Vorabzug {SHEET}"):
            with self.subTest(text):
                self.assertEqual(reader.read(text, [], "2026-03-10T09:00:00Z"), [])
                self.assertTrue(reader.read(text, [], "2026-03-10T09:00:00Z", subject=True))

    def test_the_date_of_a_plan_is_not_a_start(self):
        for text, since in {"Rev C from 2 March is approved.": "", "Rev C is valid from 2 April.": "2026-04-02", "From 2 April rev C is approved.": "2026-04-02",
                            "Rev C is approved as of 2 April.": "2026-04-02", "Index C ist ab 2. April gültig.": "2026-04-02"}.items():
            with self.subTest(text):
                self.assertEqual(start(text, "2026-03-10T09:00:00Z"), since)
        self.assertEqual(says("The plan from 2 May is approved."), set(), "a date to come")
        reader = rules.Reader(settings.defaults(), rules.Finder(settings.Register()))
        self.assertEqual(reader.in_time("Building may go ahead with rev C from 2 March.", "2026-03-10T09:00:00Z"), (True, ""))

    def test_a_mail_that_names_another_plan(self):
        reader = rules.Reader(settings.defaults(), rules.Finder(settings.Register()))
        for text in ("The roof plan A-102 comes next.", "Der Schnitt folgt.", "See section B-B.", "Der Deckenplan kommt.", "Sheet 12 is late.", "TGA-101 is late."):
            with self.subTest(text):
                self.assertTrue(reader.names_another(f"{text} Rev C is approved.", SHEET))
        for text in ("The plan is fine.", f"{SHEET} is here.", "We send the new plans on Monday.", "The doors are late.", "Rev P02 and index C"):
            with self.subTest(text):
                self.assertFalse(reader.names_another(text, SHEET))

    def test_trap_sentences(self):
        """Wishes, plans, conditions, hearsay, limits and other things than drawings: nothing is read from any of them."""
        for text in TRAPS.read_text(encoding="utf-8").splitlines():
            with self.subTest(text):
                self.assertEqual(says(text), set())

    def test_which_drawing_is_meant(self):
        for text, want in {
            f"{SHEET} is approved, see also {OTHER}.": set(), f"{SHEET} rev P02, {OTHER} is approved.": set(), f"{SHEET} is superseded by {OTHER}.": set(),
            f"{OTHER} ersetzt {SHEET}.": set(), f"{SHEET} and {OTHER} are approved.": {(SHEET, "status", "published", ""), (OTHER, "status", "published", "")},
            f"{SHEET} Index F und {OTHER} Index G sind freigegeben.": {(SHEET, "status", "published", "F"), (SHEET, "revision", "F", "F"),
                                                                       (OTHER, "status", "published", "G"), (OTHER, "revision", "G", "G")},
            f"{SHEET} P02 and {OTHER} are approved.": {(SHEET, "status", "published", "P02"), (SHEET, "revision", "P02", "P02"), (OTHER, "status", "published", "")},
            f"The door on {SHEET} is approved.": set(), f"{SHEET} rev C and {SHEET} rev D are approved.": set(),
            f"Straße: {SHEET}_P02 is approved.": set(), f"{SHEET}_P02.pdf is approved.": {(SHEET, "status", "published", "P02"), (SHEET, "revision", "P02", "P02")},
        }.items():
            with self.subTest(text):
                self.assertEqual(facts(text, only=()), want)

    def test_a_beginning_that_was_cut_off(self):
        for text in ("Rev C is not\napproved.", "We cannot say that the sheet is\napproved for construction.", "We cannot say that\n\nrev C is approved", "To do until Friday:\n- rev C approved",
                     "To do until Friday:\n\n- doors\n- rev C approved", "To do\n- rev C approved", "[ ] rev C approved", "☐ Index C freigegeben", "| Rev C | approved |", "> Rev C is approved.",
                     "Rev C is not, as Prof. Kim said, approved.", "~~Rev C is approved.~~", "Rev C ~~D~~ is approved.", "Please confirm:\nRev C is approved."):
            with self.subTest(text):
                self.assertEqual(says(text), set())
        for text in ("Still open:\n\nRev B is approved.\n\nRev C is approved.", "We still need:\nRev C is approved.\nRev D is approved.", "Hi Kim, we still do not have\nRev C is approved.",
                     "Hi all, it is not true that\nRev C is approved.", "Goals for April\n\nRev C is approved.", "Danke, aber leider nicht\nIndex C ist freigegeben.",
                     "Index C ist freigegeben\n* mit Auflagen", "Rev C is approved\n\nonly for tender.", "Rev C is approved:\nnever.", "Rev C is approved -\n- if the client agrees",
                     "Please do this until Friday.\n- Rev C approved", "As of Mon. Rev C is released.", "Voraussichtl. Index C ist freigegeben."):
            with self.subTest(text):
                self.assertEqual(says(text), set())
        for text in ("Open points:\n- doors\n- windows\n\nRev C is approved.", "Kim,\nrev C is approved.", "Hallo zusammen\n\nIndex C ist freigegeben\n\nmfg", "Hello Kim,\nrev C is approved.\nBest regards\nAlex", "Rev C is\napproved for\nconstruction.", "This is the result.\n- Rev C is approved.\n- Thanks"):
            with self.subTest(text):
                self.assertIn(("status", "published"), says(text))

    def test_word_parts_are_not_status_words(self):
        for text in ("The unapproved sheet.", "Nicht freigegebene Pläne.", "The draftsman sent it.", "Die Entwurfsplanung liegt bei."):
            with self.subTest(text):
                self.assertFalse({s for s in says(text) if s[0] == "status"})

    def test_dates_a_statement_applies_from(self):
        sent = "2026-12-10T09:00:00Z"
        for text, want in {"Gültig ab 1. April 2027.": "2027-04-01", "Valid from 15 January.": "2027-01-15", "Freigegeben ab 01.02.2027.": "2027-02-01",
                           "Effective from March 3, 2027 approved.": "2027-03-03", "Valid as of 2027-05-06.": "2027-05-06", "Ab 12.12. gültig.": "2026-12-12",
                           "Approved from 5 January.": "2027-01-05", "Approved as of 1 April 2027.": "2027-04-01", "Freigegeben ab Montag, 14.12.2026.": "2026-12-14",
                           "Approved from 15 June.": "", "Valid from 1 aprıl.": "2027-04-01", "Valid from 04/01/2027.": "", "Ab 1.4.0026 gültig.": "",
                           "Abgabe 1. April 2027.": "", "Ab 31.02.2027 gültig.": "", "Sent on 1 April.": ""}.items():
            with self.subTest(text):
                self.assertEqual(start(text, sent), want)
        self.assertEqual(start("ab 5.12.", "2027-01-10T09:00:00Z"), "2026-12-05", "the day nearest to the mail")

    def test_sentences_are_word_for_word(self):
        text = "Hello Kim,\n\nrev. C of the sheet is attached. It is valid from 1. April 2027. Thanks!\n- first point\n- second point"
        parts = rules.sentences(text)
        self.assertEqual(parts, ["Hello Kim,", "rev. C of the sheet is attached.", "It is valid from 1. April 2027.", "Thanks!", "- first point", "- second point"])
        wrapped = "The ground floor plan, revision C, with the changed doors is now\napproved for construction."
        self.assertEqual(rules.sentences(wrapped), [wrapped.replace("\n", " ")])

    def test_odd_letters(self):
        self.assertEqual(says("Index C ist İN BEARBEITUNG"), {("status", "wip"), ("revision", "C")})
        self.assertEqual(says("Index C würde freigegeben.".replace("ü", "u\u0308")), set())
        reader = rules.Reader(settings.defaults(), rules.Finder(settings.Register()))
        self.assertFalse(reader.is_fact("Das würde so passen.".replace("ü", "u\u0308")))

    def test_long_texts_stay_fast(self):
        start = time.perf_counter()
        for text in ("1. " * 100_000, "status" + " " * 300_000 + "x", "a. " * 100_000, f"{SHEET} " + "approved " * 30_000, "ab 1" + " " * 300_000, "A-" * 150_000, "x" * 56 + "\n" * 100_000):
            says(text)
        self.assertLess(time.perf_counter() - start, 5)


class Finding(Case):
    def finder(self, drawings, pattern=""):
        return rules.Finder(settings.Register(registry(self.dir / "registry.json", drawings)), pattern)

    def test_ways_to_a_drawing(self):
        f = self.finder({SHEET: {"title": "Ground floor plan", "revisions": {"P02": ("2026-01-20", "EG-Grundriss_neu.pdf")}},
                         OTHER: {"title": "First floor plan"}, "A-17": {"title": "Plan"}})
        for text, want in {f"See {SHEET}_P02.pdf": [(SHEET, "P02", "id")], f"see {SHEET.lower()} rev 2": [(SHEET, "", "id")],
                           "EG-Grundriss_neu.pdf": [(SHEET, "P02", "file name")], "The ground  floor plan is there": [(SHEET, "", "title")],
                           "A-17 and A-170": [("A-17", "", "id")], "The plan": [], "ABC-ARC-ZZ-01-DR-A-01019": [("ABC-ARC-ZZ-01-DR-A-01019", "", "id")],
                           f"Große Außenmaße, Straße: {SHEET}_P02": [(SHEET, "P02", "id")],
                           f"{SHEET} P02 and {OTHER}": [(SHEET, "P02", "id"), (OTHER, "", "id")]}.items():
            with self.subTest(text):
                self.assertEqual(f.find(text), want)

    def test_revisions_in_file_names(self):
        f = rules.Finder(settings.Register())
        for name, want in {f"{SHEET}_P02.pdf": "P02", f"{SHEET}_S2_P02.pdf": "P02", f"{SHEET}_S2-P02.pdf": "P02", f"{SHEET}_A3.pdf": "", f"{SHEET}_rev C.pdf": "C", f"{SHEET}_01.pdf": "",
                           f"{SHEET}_x.pdf": "", f"{SHEET}_20260310.pdf": "", f"{SHEET}_EN.pdf": "", f"Comments on {SHEET}_P01.docx": "", f"{SHEET}_P01_superseded.pdf": "",
                           f"{SHEET}_P01 Kommentare.pdf": "", f"{SHEET}_P01 - Ground floor.pdf": "P01"}.items():
            with self.subTest(name):
                self.assertEqual(f.attachment(name), [(SHEET, want, "id")])
        known = self.finder({SHEET: {"revisions": {"01": ("", ""), "A3": ("", "")}}})
        self.assertEqual([known.attachment(f"{SHEET}_{r}.pdf")[0][1] for r in ("01", "A3", "02")], ["01", "A3", ""], "the register knows better")

    def test_more_words_make_another_title(self):
        f = self.finder({SHEET: {"title": "Ground floor plan"}, OTHER: {"title": "Floor plan level 1"}})
        for text in ("The ground floor plan east", "ground floor plan details", "ground floor plan 2", "Floor plan level 1.1", "floor plan level 1 section"):
            with self.subTest(text):
                self.assertEqual(f.find(text), [])
        for text in ("Ground floor plan, east side", "Ground floor plan.pdf", "floor plan level 1 rev C"):
            with self.subTest(text):
                self.assertEqual(len(f.find(text)), 1)
        self.assertEqual(rules.Finder(settings.Register()).find(f"{SHEET} F90")[0][1], "", "a fire rating")

    def test_a_title_used_twice_finds_nothing(self):
        f = self.finder({SHEET: {"title": "Ground floor plan"}, OTHER: {"title": "Ground Floor Plan"}})
        self.assertEqual(f.find("The ground floor plan"), [])

    def test_the_longer_title_wins(self):
        f = self.finder({SHEET: {"title": "Ground floor plan"}, OTHER: {"title": "Ground floor plan furniture"}})
        self.assertEqual(f.find("ground floor plan furniture")[0][0], OTHER)

    def test_pattern_of_another_project(self):
        f = rules.Finder(settings.Register(), r"[A-Z]+-\d{3}")
        self.assertEqual(f.find("Plan TGA-101, not TGA-1012"), [("TGA-101", "", "id")])

    def test_revision_in_the_spelling_of_the_register(self):
        reg = settings.Register(registry(self.dir / "r.json", {SHEET: {"revisions": {"P01": ("", ""), "P02": ("", "")}}}))
        self.assertEqual(says("Rev 2 is approved.", register=reg), {("status", "published"), ("revision", "P02")})
        self.assertEqual(reg.revision(SHEET, "7"), "7")


if __name__ == "__main__":
    unittest.main()
