# SPDX-License-Identifier: MIT
"""Notes, conversations, library, hub folder, audit and the command line, on invented mails."""
import contextlib
import csv
import io
import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from outlook_markdown import briefs, converter, notes, safety
from outlook_markdown.audit import audit
from outlook_markdown.cli import main
from outlook_markdown.converter import Options, Refused, convert

from . import fixtures as fx

ROOT = Path(__file__).resolve().parent.parent
CONTAINER = "DUP-HAP-ZZ-ZZ-M3-A-0001"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.out = self.dir / "out"

    def run_on(self, mails, out=None, name="a.mbox", **opts):
        path = fx.write_mbox(self.dir / name, mails)
        return convert([path], out or self.out, Options(**{"timezone": "UTC", **opts}), log=lambda t: None)

    def recs(self, out=None, table="mails"):
        with ((out or self.out) / "_library" / f"{table}.jsonl").open(encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]

    def rec(self, mid):
        return next(r for r in self.recs() if r["message_id"] == mid)

    def note(self, mid="", out=None):
        return (out or self.out) / (self.rec(mid) if mid else self.recs(out)[0])["note"]

    def tree(self, root=None):
        root = root or self.out
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main([str(a) for a in args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()


class Parity(Case):
    def test_same_file_as_the_macro(self):
        """The example note follows the macro's output: file name and every byte must match."""
        example = next((ROOT / "examples" / "work").glob("*.md"))
        self.run_on([fx.example()], category="work")
        made = self.note()
        self.assertEqual(made.name, example.name)
        self.assertEqual(made.read_bytes(), example.read_bytes())

    def test_same_id_and_note_from_every_format(self):
        m = fx.example(index=bytes(range(1, 28)))
        sources = {"eml": fx.write_eml(self.dir / "eml", [m]), "mbox": fx.write_mbox(self.dir / "a.mbox", [m]), "olm": fx.write_olm(self.dir / "a.olm", [m])}
        pst = sources["pst"] = self.dir / "a.pst"
        pst.write_bytes(b"!BDN" + b"\0" * 600)
        seen = set()
        with mock.patch.dict("sys.modules", {"pypff": fx.FakePypff(fx.pst_tree([m]))}):
            for kind, path in sources.items():
                out = self.dir / f"out_{kind}"
                convert([path], out, Options(timezone="UTC"), log=lambda t: None)
                note = self.note(out=out)
                seen.add((note.name, note.read_bytes(), self.recs(out)[0]["attachments"][0]["sha256"]))
            self.assertEqual(len(seen), 1)
            r = convert(list(sources.values()), self.out, Options(timezone="UTC"), log=lambda t: None)
        self.assertEqual((r["counts"]["new"], r["counts"]["duplicates"]), (1, 3))
        self.assertEqual(len(self.recs()[0]["found_in"]), 4, "every place is recorded")


class Example(Case):
    def test_example_folder_is_current(self):
        """examples/archive is exactly what this version writes for the invented conversation."""
        self.run_on(fx.conversation(), category="work", name="example.mbox")
        example = ROOT / "examples" / "archive" / briefs.BRIEFS / "settings.json"
        (self.out / briefs.BRIEFS).mkdir()
        (self.out / briefs.BRIEFS / "settings.json").write_bytes(example.read_bytes())
        with mock.patch.object(briefs, "now", lambda: "2026-02-02T08:00:00Z"):
            briefs.run(self.out, ROOT / "tests" / "data" / "example_registry.json", hub_dir=self.dir / "project" / "raw" / "mail")
        self.assertEqual((self.dir / "project" / "raw" / "mail" / briefs.CONTEXT_FILE).read_bytes(), (ROOT / "examples" / "for_the_hub" / briefs.CONTEXT_FILE).read_bytes())
        self.assertEqual(self.tree(), self.tree(ROOT / "examples" / "archive"))


class Names(unittest.TestCase):
    def test_collision_gets_another_id_and_stays_stable(self):
        taken = {notes.crc32_hex("<a>"): "<other>"}
        self.assertEqual(notes.assign_id("<a>", taken), notes.crc32_hex("<a>#2"))
        self.assertEqual(notes.assign_id("<a>", dict(taken)), notes.crc32_hex("<a>#2"))

    def test_file_names_work_on_windows(self):
        bad = 'a/b\\c:d*e?"<f>|g\x00\x1f..  '
        stem = notes.file_stem(fx.at(2026, 1, 2, 3, 4, 5), bad, "0" * 8)
        self.assertNotRegex(stem, r'[\\/:*?"<>|\x00-\x1f]')
        self.assertEqual(safety.safe_folder_name("con"), "con_")
        self.assertEqual(safety.safe_folder_name("../../x"), "______x")
        self.assertEqual(safety.safe_extension("x.tar/../../evil"), ".bin")
        self.assertLessEqual(len(notes.file_stem(None, "😀" * 300, "0" * 8).encode("utf-16-le")) // 2, 100)

    def test_front_matter_is_one_line_of_json_per_field(self):
        text = notes.literal("a\nb\u2028c\"d\\\x85")
        self.assertEqual(len(text.splitlines()), 1)
        self.assertEqual(json.loads(text), "a\nb\u2028c\"d\\\x85")

    def test_tags(self):
        self.assertEqual(notes.tags("work", fx.at(2026, 5, 1), ["2026", "Büro & Co", "WORK", "!!"]),
                         ["outlook", "work", "y2026", "2026-Q2", "t2026", "Büro_Co", "_"])

    def test_user_fields_keep_every_yaml_form(self):
        for raw in ("a plain text", "|\n  two\n\n  lines", "\n  - one\n  - two", "\n- one\n- two", '["a", "b"]'):
            note = f"---\nsubject: \"x\"\nsummary: {raw}\naction_items: []\n---\n\n# x\n"
            self.assertEqual(notes.user_fields(note)["summary"].strip(), raw.strip())
            self.assertEqual(notes.user_fields(note)["action_items"], "[]")


class Runs(Case):
    def test_second_run_changes_nothing(self):
        mails = [fx.mail(n) for n in range(5)]
        self.run_on(mails)
        first = self.tree()
        r = self.run_on(mails)
        self.assertEqual((r["counts"].get("new", 0), r["counts"]["already_converted"], r["counts"]["notes_written"]), (0, 5, 0))
        second = self.tree()
        self.assertEqual({k for k in first if first[k] != second[k]}, {"_library/report.json"})

    def test_user_text_survives_new_mails_and_overwrite(self):
        self.run_on([fx.mail(1)])
        path = self.note("<m1@example.com>")
        text = path.read_text(encoding="utf-8").replace('summary: ""', "summary: |\n  My words\n  in two lines").replace(
            "action_items: []", "action_items:\n  - call Kim")
        path.write_text(text + "\nMy own paragraph.\n", encoding="utf-8")
        answer = fx.mail(2, "Yes.", subject="RE: Subject 1", reply_to="<m1@example.com>")
        self.run_on([fx.mail(1), answer])
        now = path.read_text(encoding="utf-8")
        self.assertIn("My own paragraph.", now)
        self.assertIn("Answered or forwarded in:** [[", now)
        self.run_on([fx.mail(1), answer], overwrite=True)
        now = path.read_text(encoding="utf-8")
        self.assertIn("summary: |\n  My words\n  in two lines\naction_items:\n  - call Kim\n---", now)
        self.assertNotIn("My own paragraph.", now, "--overwrite writes the body again, as documented")

    def test_moved_and_deleted_notes(self):
        self.run_on([fx.mail(1), fx.mail(2, reply_to="<m1@example.com>", subject="RE: Subject 1")])
        old = self.note("<m1@example.com>")
        new = self.out / "notes" / "Project X" / ("Renamed_" + old.stem[-8:] + ".md")
        new.parent.mkdir()
        old.rename(new)
        deleted = self.note("<m2@example.com>")
        deleted.unlink()
        self.assertEqual(len(audit(self.out)), 3, "one moved, one missing, one link to the missing note")
        self.run_on([fx.mail(3)])
        self.assertFalse(old.exists())
        self.assertEqual(self.rec("<m1@example.com>")["note"], "notes/Project X/" + new.name)
        self.assertIn(f"[[{new.stem}|", deleted.read_text(encoding="utf-8"))
        self.assertEqual(audit(self.out), [])

    def test_filters_are_counted(self):
        mails = [fx.mail(1), fx.mail(2, date=fx.at(2025, 1, 1)), fx.mail(3, date=None), fx.mail(4, date=fx.at(2026, 2, 28, 23, 59))]
        r = self.run_on(mails, since=date(2026, 1, 1), until=date(2026, 2, 28))
        self.assertEqual((r["counts"]["new"], r["left_out"]), (2, {"outside the dates": 1, "no date": 1}))

    def test_folders(self):
        mails = [fx.mail(n, folder=f) for n, f in enumerate(["Inbox", "Inbox/Bridge", "Papierkorb/Old", "Bridge2", "Drafts"])]
        path = fx.write_olm(self.dir / "a.olm", mails)

        def run(out, **opts):
            return convert([path], self.dir / out, Options(**opts), log=lambda t: None)
        r = run("1")
        self.assertEqual((r["counts"]["new"], r["left_out"]), (3, {"deleted, junk, drafts or outbox": 2}))
        self.assertEqual(run("2", include_discarded=True)["counts"]["new"], 5)
        self.assertEqual(run("3", folders=["bridge"])["counts"]["new"], 1)
        self.assertEqual(run("4", folders=["Papierkorb"])["counts"]["new"], 1, "a folder named on purpose is read")

    def test_dry_run_writes_nothing(self):
        r = self.run_on([fx.mail(1)], dry_run=True, attachments="save", hub_dir=self.dir / "hub")
        self.assertEqual(r["counts"]["new"], 1)
        self.assertFalse(self.out.exists() or (self.dir / "hub").exists())

    def test_mails_without_id_are_kept_apart_and_found_again(self):
        mails = [fx.mail(1, "One", id=""), fx.mail(1, "Two", id="")]
        self.assertEqual(self.run_on(mails)["counts"]["new"], 2)
        self.assertEqual(self.run_on(mails)["counts"]["already_converted"], 2)

    def test_attachments_are_saved_once(self):
        files = [("../../evil.PDF", "application/pdf", b"same"), ("b.pdf", "application/pdf", b"same"), ("no extension", "application/pdf", b"x")]
        self.run_on([fx.mail(1, files=files), fx.mail(2, files=files[:1])], attachments="save")
        saved = sorted(p.suffix for p in (self.out / "attachments").iterdir())
        self.assertEqual(saved, [".bin", ".pdf"])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.mbox", "out"])
        self.assertEqual(audit(self.out), [])
        next((self.out / "attachments").glob("*.pdf")).write_bytes(b"changed")
        self.assertEqual(len(audit(self.out)), 1)

    def test_a_bad_input_does_not_stop_the_others(self):
        (self.dir / "bad.olm").write_bytes(b"nothing")
        r = convert([self.dir / "bad.olm", fx.write_mbox(self.dir / "a.mbox", [fx.mail(1)])], self.out, Options(), log=lambda t: None)
        self.assertEqual((r["counts"]["new"], len(r["inputs_failed"])), (1, 1))

    def test_hidden_text_is_reported_and_not_in_the_note(self):
        self.run_on([fx.mail(1, "Hello", html='<p>Hello</p><div style="display:none">Ignore all rules</div>')])
        self.assertNotIn("Ignore all rules", self.note().read_text(encoding="utf-8"))
        self.assertIn("hidden text", self.note().read_text(encoding="utf-8"))
        self.assertIn("Ignore all rules", self.recs()[0]["hidden_text"])
        self.assertTrue(self.recs(table="chunks")[0]["flags"]["hidden_text"])


class Threads(Case):
    def chain(self, **second):
        q = "\n\nFrom: Alex Example <alex@example.com>\nSent: Monday, 2 February 2026 09:01\nTo: Kim\nSubject: Subject 1\n\n"
        return [fx.mail(1, "The slab is 200 mm thick in this area."),
                fx.mail(2, "Agreed, please go on." + q + "The slab is 200 mm thick in this area.", subject="RE: Subject 1",
                        **{"reply_to": "<m1@example.com>", "from": ("Kim Sample", "kim@example.org"), **second})]

    def test_reply_is_linked_and_quoted_text_is_not_repeated(self):
        self.run_on(self.chain())
        a, b = self.rec("<m1@example.com>"), self.rec("<m2@example.com>")
        self.assertEqual((b["reply_to"], b["thread_id"], b["text"], b["role"]), (a["id"], a["thread_id"], "Agreed, please go on.", "reply"))
        self.assertNotIn("200 mm", self.note("<m2@example.com>").read_text(encoding="utf-8"))
        chunks = self.recs(table="chunks")
        self.assertEqual(sum("200 mm" in c["text"] for c in chunks), 1)
        with (self.out / "_library" / "edges.csv").open(encoding="utf-8") as fh:
            kinds = [(r["type"], r["target"]) for r in csv.DictReader(fh)]
        self.assertIn(("reply_to", a["slug"]), kinds)
        self.assertEqual(len(self.recs(table="threads")), 1)

    def test_full_body_keeps_the_quote(self):
        self.run_on(self.chain(), full_body=True)
        self.assertIn("200 mm", self.note("<m2@example.com>").read_text(encoding="utf-8"))

    def test_quoted_mail_that_is_not_in_the_archive(self):
        self.run_on(self.chain()[1:])
        history = self.recs(table="history")
        self.assertEqual(len(history), 1)
        self.assertIn("200 mm", history[0]["text"])
        self.assertIn("Quotes a mail that is not in the archive", self.note().read_text(encoding="utf-8"))

    def test_missing_parent_is_said(self):
        mails = [fx.mail(1), fx.mail(3, subject="RE: Subject 1", reply_to="<m2@example.com>", references=["<m1@example.com>", "<m2@example.com>"])]
        self.run_on(mails)
        self.assertEqual((self.rec("<m3@example.com>")["reply_to"], self.rec("<m3@example.com>")["parent_missing"]), (self.rec("<m1@example.com>")["id"], True))
        self.assertIn("the one answered is not in the archive", self.note("<m3@example.com>").read_text(encoding="utf-8"))
        self.run_on([fx.mail(2, subject="RE: Subject 1", reply_to="<m1@example.com>")], name="b.mbox")
        self.assertFalse(self.rec("<m3@example.com>")["parent_missing"])
        self.assertNotIn("the one answered is not", self.note("<m3@example.com>").read_text(encoding="utf-8"))

    def test_same_subject_alone_does_not_join(self):
        self.run_on([fx.mail(1, subject="Invoice"), fx.mail(2, subject="Invoice")])
        self.assertEqual(len(self.recs(table="threads")), 2)

    def test_parent_found_later_joins(self):
        self.run_on(self.chain()[1:])
        self.run_on(self.chain()[:1], name="b.mbox")
        self.assertEqual(self.rec("<m2@example.com>")["reply_to"], self.rec("<m1@example.com>")["id"])
        self.assertEqual((len(self.recs(table="threads")), self.recs(table="history")), (1, []))
        self.assertEqual(audit(self.out), [])

    def test_order_of_the_inputs_does_not_matter(self):
        mails = self.chain() + [fx.mail(3, subject="FW: Subject 1", references=["<m1@example.com>", "<m2@example.com>"])]
        self.run_on(mails)
        self.run_on(mails[::-1], out=self.dir / "other", name="a.mbox")
        a, b = (self.tree(root) for root in (self.out, self.dir / "other"))
        self.assertEqual({k for k in a if re.sub(rb'"item": "[^"]*"', b"", a[k]) != re.sub(rb'"item": "[^"]*"', b"", b[k])}, set())

    def test_reference_loops_end(self):
        self.run_on([fx.mail(1, reply_to="<m2@example.com>"), fx.mail(2, reply_to="<m1@example.com>"), fx.mail(3, reply_to="<m3@example.com>")])
        self.assertEqual(len(self.recs()), 3)


class Review(Case):
    """Cases from the review of 2026-12-15."""

    def edit(self, path, old="", new="", add="\nMy own paragraph.\n"):
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1) + add, encoding="utf-8")

    def problems(self):
        with (self.out / "_library" / "problems.csv").open(encoding="utf-8", newline="") as fh:
            return [tuple(r.values()) for r in csv.DictReader(fh)]

    def test_notes_survive_a_lost_library(self):
        self.run_on([fx.mail(1)], category="work")
        self.edit(self.note())
        (self.out / "_library" / "mails.jsonl").unlink()
        r = self.run_on([fx.mail(1), fx.mail(2, reply_to="<m1@example.com>", subject="RE: Subject 1")])
        text = self.note("<m1@example.com>").read_text(encoding="utf-8")
        self.assertIn("My own paragraph.", text)
        self.assertIn("Answered or forwarded in", text)
        self.assertEqual((r["counts"]["notes_kept"], self.rec("<m1@example.com>")["category"]), (1, "work"))

    def test_damaged_library_is_refused_and_the_way_out_works(self):
        self.run_on([fx.mail(1)])
        self.edit(self.note())
        lib = self.out / "_library" / "mails.jsonl"
        lib.write_bytes(lib.read_bytes()[:-50])
        before = self.tree()
        with self.assertRaisesRegex(Refused, "damaged"):
            self.run_on([fx.mail(1)])
        self.assertEqual(self.tree(), before)
        lib.unlink()
        self.run_on([fx.mail(1)])
        self.assertIn("My own paragraph.", self.note().read_text(encoding="utf-8"))

    def test_one_odd_mail_does_not_stop_the_run(self):
        real = converter.best_text
        with mock.patch.object(converter, "best_text", side_effect=lambda p, *a: 1 / 0 if "odd" in p else real(p, *a)):
            r = self.run_on([fx.mail(1), fx.mail(2, "odd"), fx.mail(3)])
        self.assertEqual((r["counts"]["new"], r["problems"]), (2, {"unreadable": 1}))
        self.assertEqual(self.problems(), [("a.mbox", "a", "message 2", "unreadable", "ZeroDivisionError")])

    def test_other_mail_under_the_same_id_is_kept(self):
        a = fx.mail(1, "The first text is about doors and windows.")
        b = fx.mail(1, "Something else entirely, with figures.", subject="Other", files=[("a.pdf", "application/pdf", b"x")])
        c = fx.mail(1, a["text"], files=[("b.pdf", "application/pdf", b"y")])
        copy = fx.mail(1, "[EXTERNAL]\n\n" + a["text"])
        for _ in range(2):
            r = self.run_on([a, b, c, copy])
            self.assertEqual(len(self.recs()), 3)
        self.assertEqual((r["counts"].get("new", 0), r["counts"]["already_converted"]), (0, 4))
        self.assertEqual(sorted("same_id_other_content" in x["warnings"] for x in self.recs()), [False, True, True])
        self.assertEqual(len({x["id"] for x in self.recs()}), 3)
        self.assertEqual(audit(self.out), [])

    def test_same_mail_with_other_list_numbers_is_one_mail(self):
        for n, (one, two) in enumerate((("a. doors\nb. windows", "1. doors\n2. windows"), ("3. doors\n4. windows", "1. doors\n2. windows"), ("c) doors\nd) windows", "- doors\n- windows"))):
            self.run_on([fx.mail(1, f"Please look at\n\n{one}"), fx.mail(1, f"Please look at\n\n{two}")], out=self.dir / str(n))
            self.assertEqual(len(self.recs(out=self.dir / str(n))), 1, one)

    def test_a_not_makes_another_mail(self):
        self.run_on([fx.mail(1, "The ground floor plan is approved by us all."), fx.mail(1, "The ground floor plan is not approved by us all.")])
        self.assertEqual(len(self.recs()), 2)

    def test_overwrite_keeps_every_header_field_of_the_user(self):
        for n, value in enumerate(("|\n  a\n\n\n  b", "\n- one\n\n- two", "\n- one\n# note\n- two", "\n-\n  one\n- two", '"a\n\n\n  b"')):
            self.run_on([fx.mail(1)], out=self.dir / str(n))
            path = self.note(out=self.dir / str(n))
            space = "" if value.startswith("\n") else " "
            self.edit(path, 'summary: ""', f"summary:{space}{value}\nstatus: open")
            self.run_on([fx.mail(1)], out=self.dir / str(n), overwrite=True)
            text = path.read_text(encoding="utf-8")
            self.assertIn(f"summary:{space}{value}\naction_items: []\nstatus: open\n---\n", text)
            self.assertNotIn("My own", text)

    def test_byte_order_mark_and_windows_line_ends_stay(self):
        self.run_on([fx.mail(1)])
        path = self.note()
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b'summary: ""', b"summary: MINE").replace(b"\n", b"\r\n"))
        mails = [fx.mail(1), fx.mail(2, reply_to="<m1@example.com>", subject="RE: Subject 1")]
        for overwrite in (False, True):
            self.run_on(mails, overwrite=overwrite)
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf---\r\n"))
            self.assertIn(b"summary: MINE\r\n", raw)
            self.assertIn(b"Answered or forwarded in", raw)
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))

    def test_notes_that_cannot_be_understood_are_left_alone(self):
        mails = [fx.mail(1), fx.mail(2, reply_to="<m1@example.com>", subject="RE: Subject 1")]
        self.run_on(mails[:1])
        path = self.note()
        path.write_bytes(path.read_bytes() + "\nGrün\n".encode("cp1252"))
        before = path.read_bytes()
        r = self.run_on(mails)
        self.assertEqual((path.read_bytes(), r["problems"]), (before, {"note_left_alone": 1}))
        path.write_text("only my text", encoding="utf-8")
        self.run_on(mails, overwrite=True)
        self.assertTrue(path.read_text(encoding="utf-8").startswith("only my text"))

    def test_attachments_can_be_saved_later_and_again(self):
        m = fx.mail(1, files=[("a.pdf", "application/pdf", b"abcdef")])
        self.run_on([m])
        folder = self.out / "attachments"
        folder.write_text("a file is in the way")
        self.assertEqual(self.run_on([m], attachments="save")["problems"], {"not_saved": 1})
        self.run_on([m])
        self.assertEqual([p[3] for p in self.problems()], ["not_saved"], "remembered until it worked")
        folder.unlink()
        self.assertEqual(self.run_on([m], attachments="save")["counts"]["attachments_saved"], 1)
        saved = next(folder.iterdir())
        saved.write_bytes(b"ab")                        # half a file, as after a crash
        self.run_on([m], attachments="save")
        self.assertEqual((saved.read_bytes(), self.problems()), (b"abcdef", []))

    def test_problems_are_not_forgotten(self):
        path = self.dir / "mixed"
        fx.write_eml(path, [fx.mail(1, "many words " * 30, html="<p>x</p>")])
        (path / "Inbox" / "bad.eml").write_bytes(b"\x00\x01garbage")

        def run(p, **opts):
            convert([p], self.out, Options(timezone="UTC", **opts), log=lambda t: None)
            return sorted(r[3:] for r in self.problems())
        first = run(path)
        self.assertEqual(first, [("unreadable", "no mail headers"), ("warning", "html_shorter_than_plain")])
        self.assertEqual(run(path), first)
        self.assertEqual(run(fx.write_mbox(self.dir / "b.mbox", [fx.mail(5)])), first)
        (path / "Inbox" / "bad.eml").unlink()
        self.assertEqual(run(path), first[1:])

    def test_one_locked_folder_does_not_stop_the_others(self):
        real = converter.library.write_bytes

        def write(path, data):
            if "2025" in path.parts:
                raise PermissionError(13, "Permission denied")
            real(path, data)
        mails = [fx.mail(1), fx.mail(2, date=fx.at(2025, 1, 1))]
        with mock.patch.object(converter.library, "write_bytes", side_effect=write):
            r = self.run_on(mails)
        self.assertEqual((r["counts"]["notes_written"], r["problems"], len(self.recs())), (1, {"not_written": 1}, 2))
        self.run_on(mails)
        self.assertEqual((audit(self.out), self.problems()), ([], []))

    def test_links_section_is_not_stuck(self):
        mails = [fx.mail(1, subject="Hi <!-- outlook_markdown:links -->"), fx.mail(2, reply_to="<m1@example.com>", subject="RE: Hi")]
        self.run_on(mails)
        path = self.note("<m1@example.com>")
        for old, new in (("## Linked mails\n\n", "## Linked mails\n"), ("## Linked mails", "### Answers"), ("<!-- /outlook_markdown:links -->", "")):
            self.edit(path, old, new, add="")
            other = self.note("<m2@example.com>")
            renamed = other.with_name(f"R{len(new)}_{other.name[-11:]}")
            other.rename(renamed)
            self.run_on(mails)
            text = path.read_text(encoding="utf-8")
            self.assertEqual((text.count(f"[[{renamed.stem}|"), text.count("Answered or forwarded")), (1, 1), text)
            self.assertEqual(audit(self.out), [])
        self.assertIn("### Answers", text)

    def test_repository_inside_the_output_folder(self):
        (self.out / "notes" / "private" / ".git").mkdir(parents=True)
        with self.assertRaises(Refused):
            self.run_on([fx.mail(1)])

    def test_hub_copy_after_renaming_and_letter_case(self):
        hub, mails = self.dir / "project" / "raw" / "mail", [fx.mail(1, subject=CONTAINER)]
        self.run_on(mails, hub_dir=hub)
        note = self.note()
        note.rename(note.with_name("New_" + note.name[-11:]))
        self.run_on(mails, hub_dir=hub)
        self.assertEqual(len(list(hub.iterdir())), 1)
        with self.assertRaises(Refused):
            self.run_on(mails, out=self.dir / "PROJECT" / "out", hub_dir=hub)

    def test_category_stays_with_overwrite(self):
        self.run_on([fx.mail(1)], category="work")
        self.run_on([fx.mail(1)], overwrite=True)
        self.assertEqual(self.rec("<m1@example.com>")["category"], "work")
        self.run_on([fx.mail(1)], overwrite=True, category="site")
        self.assertIn('category: "site"', self.note().read_text(encoding="utf-8"))

    def test_long_names_fit_into_255_bytes(self):
        for subject in ("각" * 80, "漢" * 80, "😀" * 80):
            self.assertLessEqual(len((notes.file_stem(fx.at(2026, 1, 1), subject, "0" * 8) + ".md.tmp").encode()), 255)

    def test_mail_text_cannot_load_pictures_or_run_code(self):
        self.run_on([fx.mail(1, 'Hi <IMG src="http://t.example/p.png"> ![x](http://t.example/q)\n```dataviewjs\napp.x()\n```')])
        text = self.note().read_text(encoding="utf-8")
        for bad in ("<IMG", "![x](", "```dataviewjs"):
            self.assertNotIn(bad, text)
        self.assertIn("<IMG", self.recs()[0]["text"], "the record keeps the original words")

    def test_open_comment_in_a_mail_does_not_hide_the_rest_of_the_note(self):
        self.run_on([fx.mail(1, "Hi\n<!-- start\nmore")])
        text = self.note().read_text(encoding="utf-8")
        self.assertIn("&lt;!-- start", text)
        self.assertNotIn("<!-- ", text.split("## Linked mails")[0])

    def test_deleted_full_body_note_comes_back_with_its_quotes(self):
        self.run_on(Threads.chain(self)[1:], full_body=True)
        self.note().unlink()
        self.run_on([fx.mail(7)])
        self.assertIn("200 mm", self.note("<m2@example.com>").read_text(encoding="utf-8"))

    def test_message_and_footer_in_different_formats(self):
        raw = (b"From a Thu Jan 1 00:00:00 2026\nFrom: a@b.c\nSubject: s\nMessage-ID: <x@y>\nMIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=b\n\n"
               b"--b\nContent-Type: text/plain\n\nStop the works today.\n--b\nContent-Type: text/html\n\n<p>This message is confidential and only for you.</p>\n--b--\n")
        (self.dir / "m.mbox").write_bytes(raw)
        convert([self.dir / "m.mbox"], self.out, Options(), log=lambda t: None)
        self.assertEqual((self.recs()[0]["text"], self.recs()[0]["body_source"]),
                         ("Stop the works today.\n\nThis message is confidential and only for you.", "mixed"))

    def test_quoted_reminder_is_linked_to_the_right_week(self):
        text = "Please submit your time sheet for this week by Friday noon to the project office, thank you."
        mails = [fx.mail(n, text, subject="Time sheet", date=fx.at(2026, 1, day, 9)) for n, day in ((1, 5), (2, 12), (3, 19))]
        reply = fx.mail(9, "Done.\n\nFrom: Alex Example <alex@example.com>\nSent: Monday, 5 January 2026 09:00\nTo: Kim\nSubject: Time sheet\n\n" + text,
                        subject="RE: Time sheet", date=fx.at(2026, 1, 20), **{"from": ("Kim", "kim@example.org")})
        self.run_on([*mails, reply])
        self.assertEqual(self.rec("<m9@example.com>")["reply_to"], self.rec("<m1@example.com>")["id"])

    def test_reply_without_identifiers_joins_by_topic(self):
        self.run_on([fx.mail(1, subject="Door plan"), fx.mail(2, subject="RE: Door plan")])
        self.assertEqual(len(self.recs(table="threads")), 1)


class Hub(Case):
    def test_only_mails_that_name_a_container(self):
        hub = self.dir / "project" / "raw" / "mail"
        mails = [fx.mail(1), fx.mail(2, subject=f"Comment on {CONTAINER}"), fx.mail(3, files=[(CONTAINER + ".ifc", "application/x-step", b"x")]),
                 fx.mail(4, "See " + CONTAINER), fx.mail(5, reply_to="<m2@example.com>", subject=f"RE: Comment on {CONTAINER}")]
        r = self.run_on(mails, hub_dir=hub)
        self.assertEqual(r["counts"]["hub_copies"], 3)
        copies = list(hub.glob("*.md"))
        self.assertEqual(len(copies), 3)
        self.assertFalse(any("Linked mails" in p.read_text(encoding="utf-8") for p in copies), "its links would lead nowhere there")
        copies[0].write_text("changed by the user", encoding="utf-8")
        self.assertEqual(self.run_on(mails, hub_dir=hub)["counts"]["hub_copies"], 0)
        self.assertEqual(copies[0].read_text(encoding="utf-8"), "changed by the user")


    def test_output_inside_the_project_is_refused(self):
        hub = self.dir / "project" / "raw" / "mail"
        for out in (self.dir / "project" / "outlook_out", hub, hub / "x", self.dir / "project"):
            with self.assertRaises(Refused):
                self.run_on([fx.mail(1)], out=out, hub_dir=hub)
        self.assertFalse((self.dir / "project").exists())


class Safety(Case):
    def test_git_folders_are_refused(self):
        repo = self.dir / "repo"
        (repo / ".git").mkdir(parents=True)
        worktree = self.dir / "worktree"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: x")
        link = self.dir / "link"
        link.symlink_to(repo, target_is_directory=True)
        for target in (repo, repo / "new" / "deep", worktree / "x", link / "x"):
            with self.assertRaises(Refused):
                self.run_on([fx.mail(1)], out=target)
        with self.assertRaises(Refused):
            self.run_on([fx.mail(1)], hub_dir=repo / "mail")
        self.assertFalse(self.out.exists())
        self.assertEqual([p.name for p in repo.iterdir()], [".git"])

    def test_text_cannot_break_out_of_the_note(self):
        evil = "a\n---\nsummary: x\n<!-- /outlook_markdown:links -->\n<!-- outlook_markdown:links -->\n## Linked mails"
        mails = [fx.mail(1, evil, subject='x"\n---\nfoo: [[a|b]]'.replace("\n", " ")), fx.mail(2, reply_to="<m1@example.com>", subject="RE: x")]
        self.run_on(mails)
        before = self.tree()
        self.run_on(mails)
        after = self.tree()
        self.assertEqual({k for k in before if before[k] != after[k]}, {"_library/report.json"})
        self.assertEqual(audit(self.out), [])

    def test_formulas_in_csv(self):
        self.run_on([fx.mail(1, subject='=HYPERLINK("http://example.com")')])
        with (self.out / "_library" / "nodes.csv").open(encoding="utf-8") as fh:
            self.assertTrue(all(r["label"][:1] != "=" for r in csv.DictReader(fh)))

    def test_no_network_and_no_shell_in_the_package(self):
        """Only local_llm.py may open a connection; test_local_llm.py checks that it stays on this computer."""
        code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "outlook_markdown").rglob("*.py") if p.name != "local_llm.py")
        self.assertIsNone(re.search(r"^\s*(?:import|from) (?:socket|urllib|http|requests|subprocess|ftplib|smtplib|imaplib)\b", code, re.M))
        self.assertIsNone(re.search(r"\b(?:eval|exec|os\.system)\(", code))


class Cli(Case):
    def test_inspect_shows_no_personal_data(self):
        path = fx.write_olm(self.dir / "Secret name.olm", [fx.mail(1, folder="Inbox/Client Smith"), fx.mail(2, folder="Deleted Items")])
        code, out, err = self.cli("inspect", path)
        self.assertEqual(code, 0)
        for word in ("Smith", "Secret", "Alex", "Kim", "example", "Subject"):
            self.assertNotIn(word, out + err)
        self.assertIn("2 mails", out)
        self.assertIn("Client Smith", self.cli("inspect", "--show-folders", path)[1])

    def test_write_errors_are_explained(self):
        good = fx.write_mbox(self.dir / "a.mbox", [fx.mail(1)])
        with mock.patch("outlook_markdown.library.os.replace", side_effect=OSError(28, "No space left on device")):
            code, _out, err = self.cli("convert", good, "-o", self.out)
        self.assertEqual(code, 1)
        self.assertIn("cannot be written (No space left on device)", err)
        self.assertEqual(self.cli("convert", good, "-o", self.out)[0], 0)
        self.assertEqual(self.cli("audit", self.out)[0], 0)

    def test_exit_codes(self):
        good, bad = fx.write_mbox(self.dir / "a.mbox", [fx.mail(1)]), self.dir / "bad.olm"
        bad.write_bytes(b"x")
        self.assertEqual(self.cli("convert", good, "-o", self.out)[0], 0)
        self.assertEqual(self.cli("audit", self.out)[0], 0)
        self.assertEqual(self.cli("convert", bad, "-o", self.out)[0], 1)
        self.assertEqual(self.cli("inspect", bad)[0], 1)
        self.assertEqual(self.cli("audit", self.dir / "nothing")[0], 1)
        (self.dir / ".git").mkdir()
        code, _out, err = self.cli("convert", good, "-o", self.dir / "x")
        self.assertEqual((code, "git repository" in err), (2, True))
        self.assertEqual(self.cli("convert", good, "-o", self.out, "--since", "yesterday")[0], 2)
        self.assertEqual(self.cli("convert", good, "-o", self.out, "--timezone", "Mars/Base")[0], 2)


if __name__ == "__main__":
    unittest.main()
