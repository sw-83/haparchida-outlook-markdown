# SPDX-License-Identifier: MIT
"""Regression tests for the bugs found in the full review before release 0.11.0. All mails are invented."""
import contextlib
import io
import json
import tempfile
import time
import unittest
from pathlib import Path

from outlook_markdown import body, briefs, cli, library, local_llm, mail_parts, notes, readers, rules, settings
from outlook_markdown.readers import common, eml

A, B, S = "ABC-ARC-ZZ-01-DR-A-0101", "ABC-ARC-ZZ-01-DR-A-0102", "ABC-ARC-ZZ-ZZ-DR-A-0201"


def register(drawings, folder):
    entities = []
    for cid, (title, revisions) in drawings.items():
        entities.append({"key": f"container:{cid}", "resolved": {"title": {"value": title}}})
        entities += [{"key": f"revision:{cid}/{r}", "resolved": {}} for r in revisions]
    path = Path(folder) / "registry.json"
    path.write_text(json.dumps({"schema": "haparchida.registry/1", "entities": entities}), encoding="utf-8")
    return settings.Register(path)


def record(subject, text, attachments=()):
    return {"id": "aaaaaaaa", "doc_id": "d", "note": "n.md", "thread_id": "t", "subject": subject, "main_text": text, "role": "new",
            "sent_utc": "2026-03-10T10:00:00Z", "received_utc": "", "from": {"name": "", "email": "kim@example.org"}, "to": [], "cc": [],
            "attachments": [{"name": a, "inline": False} for a in attachments]}


class RuleCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.known = register({A: ("Floor plan Level 1", ["A", "B", "C"]), B: ("Floor plan Level 2", ["A"]),
                               S: ("Section A-A, ground floor", ["A"])}, self.tmp.name)

    def says(self, subject, text="Hi", attachments=(), pattern="", known=None):
        reader = rules.Reader(settings.defaults(), rules.Finder(known or self.known, pattern))
        return {(s["container"], s["key"], s["value"]) for s in briefs.brief(record(subject, text, attachments), reader, [])["statements"]}


class Rules(RuleCase):
    def test_for_information_is_not_an_approval(self):
        for text in ("Rev C is released for information.", "Index C ist zur Information freigegeben.", "Rev C is approved for reference.",
                     "The plan is approved for your information."):
            with self.subTest(text):
                self.assertEqual(self.says(A, text), set())
        self.assertEqual(self.says(f"{A} zur Information freigegeben"), set())
        self.assertEqual(self.says(A, "Please find attached rev C for your information."), {(A, "revision", "C")})

    def test_the_next_sentence_takes_it_back(self):
        for text in ("Not for construction.", "Nicht für die Ausführung.", "For tender only.", "Stairs excluded.", "Without the stairs.", "Pending the survey.",
                     "Draft status.", "No.", "Sorry, my mistake.", "Ignore the above.", "Please disregard.", "Cancel that.", "Correction: rev B.",
                     "Or so I thought.", "Until further notice.", "Ohne die Treppe.", "Bis auf Weiteres.", "Korrektur: Index B."):
            with self.subTest(text):
                self.assertEqual(self.says(A, f"Rev C is approved. {text}"), set())
        for text in ("No comments.", "Please print it.", "Keine Anmerkungen.", "The site office has a copy.", "Thank you."):
            with self.subTest(text):
                self.assertIn((A, "status", "published"), self.says(A, f"Rev C is approved. {text}"))

    def test_long_runs_of_hyphens_take_no_time(self):
        reader = rules.Reader(settings.defaults(), rules.Finder(self.known, ""))
        start = time.perf_counter()
        reader.names_another("A-" * 50_000, A)
        self.assertLess(time.perf_counter() - start, 3)

    def test_file_name_endings_are_not_revisions(self):
        for end in ("LP5", "OG1", "KW12", "M50"):
            with self.subTest(end):
                self.assertEqual(self.says("Hello", attachments=[f"{A}_{end}.pdf"]), set())
        for end in ("C", "P04", "C01", "D"):
            with self.subTest(end):
                self.assertEqual(self.says("Hello", attachments=[f"{A}_{end}.pdf"]), {(A, "revision", end)})

    def test_files_about_a_drawing_are_not_the_drawing(self):
        for end in ("rejected.pdf", "zurückgezogen.pdf", "abgelehnt.pdf", "not approved.pdf", "Fragen.docx", "RFI 12.pdf", "questions.docx"):
            with self.subTest(end):
                self.assertEqual(self.says("Hello", attachments=[f"{A}_C_{end}"]), set())
        for end in ("S2.pdf", "Floor plan Level 1.pdf", "2026-03-10.pdf", "(1).pdf"):
            with self.subTest(end):
                self.assertEqual(self.says("Hello", attachments=[f"{A}_C_{end}"]), {(A, "revision", "C")})

    def test_a_limit_in_the_next_sentence_counts(self):
        for text in ("Index C ist freigegeben. Allerdings nur für die Ausschreibung.", "Rev C is approved. Except for the stairs.",
                     "Rev C is approved. This applies only to the tender.", "Rev C is approved.\n\nHowever, the stairs are not."):
            with self.subTest(text):
                self.assertEqual(self.says(A, text), set())
        self.assertIn((A, "status", "published"), self.says(A, "Rev C is approved. Thank you for the quick work."))

    def test_an_approval_of_another_document(self):
        for subject, text in ((A, "Rev C of the door schedule is ready. Rev C is approved."),
                              (A, "Wir haben die Türliste Index C geprüft. Index C ist freigegeben."),
                              ("Question", "The floor plan level 1 ventilation is attached. The plan is approved."),
                              (S, "The ground floor plan is approved.")):
            with self.subTest(text):
                self.assertNotIn("published", {v for _c, _k, v in self.says(subject, text)})
        self.assertIn((S, "status", "published"), self.says(S, "The drawing is approved."))

    def test_a_longer_number_is_another_drawing(self):
        known = register({"A-101": ("Floor plan Level 1", ["A", "C"])}, self.tmp.name)
        for subject in ("Plan A-101.5", "Plan A-101/2"):
            with self.subTest(subject):
                self.assertEqual(self.says(subject, "The plan is approved.", pattern=r"[A-Z]+-\d{3}", known=known), set())
        self.assertEqual(self.says("Hello", attachments=["A-101_C.pdf"], pattern=r"[A-Z]+-\d{3}", known=known), {("A-101", "revision", "C")})
        self.assertEqual(self.says("Plan A-101.", "The plan is approved.", pattern=r"[A-Z]+-\d{3}", known=known), {("A-101", "status", "published")})

    def test_what_was_valid_is_not_valid(self):
        for text in ("The attached rev B was valid.", "The enclosed index B was current yesterday."):
            with self.subTest(text):
                self.assertEqual(self.says(A, text), set())
        self.assertEqual(self.says(A, "Rev B was sent today."), {(A, "revision", "B")})

    def test_a_key_with_a_space_is_read_from_the_registry(self):
        path = Path(self.tmp.name) / "spaces.json"
        path.write_text(json.dumps({"schema": "haparchida.registry/1", "entities": [
            {"key": "container:Plan%2001%20EG", "key_raw": "container:Plan 01 EG", "resolved": {"title": {"value": "x"}}}]}), encoding="utf-8")
        self.assertEqual(list(settings.Register(path).drawings), ["Plan 01 EG"])


class Model(RuleCase):
    def reading(self, sentence, fact, revision="B"):
        rec, reader = record(A, sentence), rules.Reader(settings.defaults(), rules.Finder(self.known))
        facts = [{"sentence": sentence, "container": A, "named": f"Index {revision}", "revision": revision, "fact": fact}]
        return local_llm.accept(rec, {"facts": facts}, reader)

    def test_an_invalid_revision_is_never_current(self):
        self.assertEqual(self.reading("Index B ist ungültig.", "current"), [])
        self.assertIn("current", local_llm.CLAIMS)

    def test_for_information_is_not_approved_by_the_model(self):
        self.assertEqual([s for s in self.reading("Index B ist zur Information freigegeben.", "approved") if s["value"] == "published"], [])

    def test_models_that_run_elsewhere_are_refused(self):
        for name in ("gpt-oss:120b-cloud", "some-model:cloud"):
            with self.subTest(name), self.assertRaises(local_llm.ModelError):
                local_llm.Client("ollama", model=name)
        client = local_llm.Client("ollama", model="local-model:8b")
        client.model = ""
        client._call = lambda *a, **k: {"data": [{"id": "gpt-oss:120b-cloud"}, {"id": "gemma:4b"}]}
        self.assertEqual(client._only_model(), "gemma:4b")


class Bodies(unittest.TestCase):
    def test_a_wrapped_quoted_line_is_not_the_senders(self):
        quoted = "> Dear all, we checked the plan again and it is false to say that"
        parsed = mail_parts.parse_body(f"I do not agree.\n\nOn 9 March 2026 Kim wrote:\n{quoted}\nrev C is approved.\n> Best regards\n> Kim")
        self.assertNotIn("rev C is approved", parsed["own"])
        self.assertIn("rev C is approved", parsed["segments"][0]["text"])
        answer = mail_parts.parse_body("On 9 March 2026 Kim wrote:\n> Which revision is it\nRev C is approved.\n> Best regards\n> Kim")
        self.assertIn("Rev C is approved.", answer["own"])

    def test_a_quoted_line_wrapped_twice_is_not_the_senders(self):
        first = "> Dear all, we checked the plan again and it is false to say that the"
        second = "new revision of the plan may be used on the site, because nobody said"
        for last in (f"Rev C of {A} is approved.", "rev C is approved."):
            parsed = mail_parts.parse_body(f"I do not agree.\n\nOn 9 March 2026 Kim wrote:\n{first}\n{second}\n{last}\n> Best regards\n> Kim")
            with self.subTest(last):
                self.assertEqual(parsed["own"], "I do not agree.")
                self.assertIn("is approved", parsed["segments"][0]["text"])
        answer = mail_parts.parse_body(f"On 9 March 2026 Kim wrote:\n{first}\n{second}\n\nI see it differently.\n> Best regards\n> Kim")
        self.assertIn("I see it differently.", answer["own"])

    def test_sizes_in_percent(self):
        for css, shown in (("font-size:1%", False), ("font-size:5%", False), ("font:1% Arial", False), ("font-size:90%", True), ("font:100% Arial", True)):
            with self.subTest(css):
                got = body.best_text(html=f'<p>Hello</p><p style="{css}">Rev C is approved.</p>')
                self.assertEqual("approved" in got.text, shown)

    def test_control_characters_are_removed(self):
        self.assertEqual(body.clean("a\x1b[2Jb\x07c\x7f\td\x0be\x0cf"), "a[2Jbc    d\ne\nf")

    def test_a_sentence_about_writing_is_no_quote(self):
        text = "Hi Lee,\n\nOn Tuesday the client wrote to us about the door:\nhe wants it moved.\n\nPlease order the new door today."
        self.assertIn("Please order the new door today.", mail_parts.parse_body(text)["own"])
        self.assertEqual(mail_parts.parse_body("Yes.\n\nOn Tuesday, 10 March 2026 at 09:15 Kim wrote:\nIs it ready?")["own"], "Yes.")
        self.assertEqual(mail_parts.parse_body("Yes.\n\nOn Tuesday Kim Sample wrote:\n> Is it ready?")["own"], "Yes.")

    def test_hidden_by_other_style_rules(self):
        for css, html in (("#h{display:none}", '<p id="h">Rev C is approved.</p>'), ("div p.h{display:none}", '<div><p class="h">Rev C is approved.</p></div>'),
                          ("h6{display:none}", "<h6>Rev C is approved.</h6>"), (".a .h{font-size:0}", '<div class="a"><p class="h">Rev C is approved.</p></div>')):
            with self.subTest(css):
                got = body.best_text(html=f"<html><head><style>{css}</style></head><body><p>Hello</p>{html}</body></html>")
                self.assertIn("Hello", got.text)
                self.assertNotIn("approved", got.text)
                self.assertIn("approved", got.hidden)

    def test_which_style_rule_wins(self):
        for css, html, shown in (("p{display:none} .x{display:block}", '<p class="x">Text</p>', True), ("#a{display:none} .x{display:block}", '<p class="x" id="a">Text</p>', False),
                                 (".a > p{display:none}", '<div class="a"><div><p>Text</p></div></div>', True), (".a > p{display:none}", '<div class="a"><p>Text</p></div>', False),
                                 ("p{display:none}", '<p style="display:block">Text</p>', True), ("@media print{p{display:none}}", "<p>Text</p>", True)):
            with self.subTest(css):
                got = body.best_text(html=f"<html><head><style>{css}</style></head><body><p style='display:block'>Hello</p>{html}</body></html>")
                self.assertEqual("Text" in got.text, shown)

    def test_pictures_from_the_web_stay_off(self):
        for text in ("![x][1]\n\n[1]: http://tracker.example/a.png", "![a[b]](http://tracker.example/a.png)", "![x](http://tracker.example/a.png)"):
            with self.subTest(text):
                self.assertNotIn("![", notes.defuse(text))
        for text in ('<image src="http://tracker.example/a.png">', '<div style="background:url(http://tracker.example/a.png)">', '<body background="http://tracker.example/a.png">',
                     '<frame src="http://tracker.example">', '<track src="http://tracker.example">', '<meta http-equiv="refresh" content="0;url=http://tracker.example">', "<p\nstyle='x'>"):
            with self.subTest(text):
                self.assertNotIn("<", notes.defuse(text))
        for text in ("<https://example.org/a>", "<mailto:kim@example.org>", "<kim@example.org>", "2 < 3", "a <- b"):
            with self.subTest(text):
                self.assertEqual(notes.defuse(text), text)
        rec = {"subject": '<img src="http://tracker.example/a.png"> <!-- x', "from": {"name": "K", "email": ""}, "date_local": "", "category": "c",
               "categories": [], "attachments": [], "topic": ""}
        page = notes.render(rec, "Text").partition("\n---\n\n")[2]
        self.assertNotIn("<img", page)
        self.assertNotIn("<!--", page)


class Readers(unittest.TestCase):
    def test_addresses_of_any_usual_form(self):
        for value, want in {
            "info@office.example <info@office.example>": ["info@office.example"],
            "kim@example.org; lee@example.org": ["kim@example.org", "lee@example.org"],
            '"Sample, Kim" <kim@example.org>, info@office.example <info@office.example>': ["kim@example.org", "info@office.example"],
            "kim@example.org (Kim Sample)": ["kim@example.org"],
            "Team: kim@example.org, lee@example.org;": ["kim@example.org", "lee@example.org"],
            "undisclosed-recipients:;": [],
        }.items():
            with self.subTest(value):
                self.assertEqual([p.email for p in common.people([value]) if p.email], want)
        self.assertEqual(common.people(['"Sample, Kim" <kim@example.org>'])[0].name, "Sample, Kim")
        self.assertEqual([p.email for p in common.people(["(" * 50000 + ")" * 50000 + " kim@example.org"]) if p.email], ["kim@example.org"])

    def test_a_damaged_attached_mail_does_not_take_the_outer_one(self):
        raw = ("From: kim@example.org\nSubject: outer\nMIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=b\n\n--b\nContent-Type: text/plain\n\n"
               "Outer text\n--b\nContent-Type: message/rfc822\n\nFrom: lee@example.org\nSubject: inner\nContent-Type: multipart/mixed\n\n"
               "Grüße\n--b--\n").encode("cp1252")
        mail = eml.parse(raw)
        self.assertIn("Outer text", getattr(mail, "plain", ""))
        self.assertEqual(len(mail.attachments), 1)

    def test_a_sentence_does_not_split_an_mbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.mbox"
            path.write_bytes(b"From a Thu Jan 1 00:00:00 2026\nFrom: a@b.c\nSubject: s\n\nHello\n\nFrom Monday on these hold:\nDoor: closed\n\n"
                             b"From b@b.c\nFrom: a@b.c\nSubject: t\n\nTwo\n\nFrom - Thu Jan 01 00:00:00 2026\nFrom: a@b.c\nSubject: u\n\nThree\n")
            got = [m.plain.strip() for m in readers.read(path)]
        self.assertEqual(got, ["Hello\n\nFrom Monday on these hold:\nDoor: closed", "Two", "Three"])


class WholeRun(unittest.TestCase):
    def convert(self, *mails):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src, out = Path(tmp.name) / "in", Path(tmp.name) / "out"
        src.mkdir()
        for n, raw in enumerate(mails):
            (src / f"{n}.eml").write_bytes(raw)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["convert", str(src), "--out", str(out)])
        return code, library.read_jsonl(out / library.LIBRARY / "mails.jsonl"), out

    def test_an_invisible_character_does_not_stop_the_run(self):
        good = b"From: a@example.org\nSubject: Good\nMessage-ID: <1@x>\nDate: Tue, 10 Mar 2026 10:00:00 +0000\n\nText\n"
        code, recs, out = self.convert(good, good.replace(b"Good", b"=?utf-8?q?Pl=00an?=").replace(b"<1@x>", b"<2@x>"))
        self.assertEqual((code, len(recs)), (0, 2))
        self.assertFalse(any("\0" in p.read_text(encoding="utf-8") for p in out.rglob("*") if p.is_file()))

    def test_opposite_decisions_stay_two_mails(self):
        one = b"From: a@example.org\nSubject: Plan\nMessage-ID: <1@x>\nDate: Tue, 10 Mar 2026 10:00:00 +0000\n\nRev C is approved. Please print it for the site today.\n"
        self.assertEqual(len(self.convert(one, one.replace(b"approved", b"rejected"))[1]), 2)


if __name__ == "__main__":
    unittest.main()
