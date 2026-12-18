# SPDX-License-Identifier: MIT
"""Mail briefs: what is read from a mail, what is left to people, and what the hub gets. All mails are invented."""
import hashlib
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from outlook_markdown import briefs, settings, timeline
from outlook_markdown.audit import audit

from . import fixtures as fx
from .test_convert import Case

SHEET, OTHER = "ABC-ARC-ZZ-01-DR-A-0101", "ABC-ARC-ZZ-02-DR-A-0102"
EXAMPLE = Path(__file__).parent / "data" / "mail_context_example.jsonl"
EXAMPLE_HASH = "492331f2ca8be2c2424af29732bc81886fca73e22dd61dc06de22a250a4955b4"     # the same file and hash are in haparchida-aec-orchestrator


def registry(path: Path, drawings: dict) -> Path:
    """drawings: ID -> {'title', 'status', 'revision', 'revisions': {rev: (date, file name)}}"""
    entities = []
    for cid, d in drawings.items():
        entities.append({"key": f"container:{cid}", "type": "container",
                         "resolved": {k: {"value": d[k], "state": "agreed"} for k in ("title", "status", "revision") if d.get(k)}})
        for rev, (day, name) in d.get("revisions", {}).items():
            entities.append({"key": f"revision:{cid}/{rev}", "type": "revision",
                             "resolved": {"uploaded_at": {"value": day, "state": "agreed"}, "artifact.filename": {"value": name, "state": "agreed"}}})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": "haparchida.registry/1", "generated_at": "2026-04-01T08:00:00Z", "entities": entities}), encoding="utf-8")
    return path


class BriefCase(Case):
    def brief(self, *args, code=0):
        got, out, err = self.cli("brief", self.out, *args)
        self.assertEqual(got, code, out + err)
        return out + err

    def briefs(self):
        return {b["mail_id"]: b for b in map(json.loads, (self.out / "_briefs" / "briefs.jsonl").read_text(encoding="utf-8").splitlines())}

    def of(self, mid):
        return self.briefs()[self.rec(mid)["id"]]

    def settings(self, **changes):
        path = self.out / "_briefs" / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**settings.defaults(), **changes}), encoding="utf-8")

    def registry(self, **more):
        return registry(self.dir / "project" / "_orchestrator" / "registry.json", {SHEET: {"title": "Ground floor plan", "revisions": {"C": ("", "")}}, **more})

    def facts(self, mid):
        return {(s["container"], s["key"], s["value"], s["revision"]) for s in self.of(mid)["statements"]}


class Briefs(BriefCase):
    def test_statements_with_their_source(self):
        self.run_on([fx.mail(1, f"Hello,\n\n{SHEET} rev C is approved for construction.", date=fx.at(2026, 3, 12, 15, 40))])
        self.settings(parties={"example.com": {"role": "Client", "may_approve": True}, "example.org": {"role": "architect"}})
        self.brief()
        b = self.of("<m1@example.com>")
        self.assertEqual((b["from"]["role"], b["to"][0]["role"], b["sent"]), ("Client", "architect", "2026-03-12T15:40:00Z"))
        self.assertEqual(self.facts("<m1@example.com>"), {(SHEET, "status", "published", "C"), (SHEET, "revision", "C", "C")})
        status = next(s for s in b["statements"] if s["key"] == "status")
        self.assertEqual((status["quote"], status["approver"], status["read_by"]), (f"{SHEET} rev C is approved for construction.", True, "rule"))

    def test_the_drawing_of_the_conversation(self):
        self.run_on([fx.mail(1, f"The sheet {SHEET} is here."), fx.mail(2, "Rev C is approved.", subject="RE: Subject 1", reply_to="<m1@example.com>"),
                     fx.mail(3, "Rev D is approved.")])
        self.brief()
        self.assertIn((SHEET, "status", "published", "C"), self.facts("<m2@example.com>"))
        self.assertEqual(self.of("<m2@example.com>")["containers"], [{"id": SHEET, "found_by": "conversation"}])
        self.assertNotIn(self.rec("<m3@example.com>")["id"], self.briefs(), "which drawing is meant is not known")

    def test_other_things_in_a_conversation_about_one_drawing(self):
        self.run_on([fx.mail(1, f"The sheet {SHEET} is here."), *(fx.mail(n, text, subject="RE: Subject 1", reply_to="<m1@example.com>") for n, text in enumerate(
            ("The invoice of March is approved.", "Der Nachtrag 4 ist genehmigt.", "Your holiday in May is approved, enjoy!", "Approved."), 2))])
        self.brief()
        self.assertEqual([self.briefs().get(self.rec(f"<m{n}@example.com>")["id"], {}).get("statements") for n in range(1, 6)], [[]] * 5)

    def test_one_odd_mail_does_not_stop_the_run(self):
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved."), fx.mail(2, f"{SHEET} rev D is approved.")])
        real, first = briefs.brief, self.rec("<m1@example.com>")["id"]

        def odd(rec, *args):
            if rec["id"] == first:
                raise KeyError("x")
            return real(rec, *args)
        with mock.patch.object(briefs, "brief", odd):
            self.assertIn("Not read: 1 mail", self.brief())
        self.assertIn((SHEET, "status", "published", "D"), self.facts("<m2@example.com>"))

    def test_struck_words_say_nothing(self):
        self.run_on([fx.mail(1, "", html=f"<p>See {SHEET}.</p><p><s>{SHEET} rev Y is approved.</s></p>"
                                         f"<p>{SHEET} <span style='text-decoration:line-through'>rev Y</span> rev Z is approved.</p>")])
        self.brief()
        self.assertEqual(self.facts("<m1@example.com>"), set())

    def test_two_drawings_and_no_name_in_the_sentence(self):
        self.run_on([fx.mail(1, f"I send {SHEET} and {OTHER} today.\n\nRevision C is approved.")])
        self.brief()
        self.assertFalse([f for f in self.facts("<m1@example.com>") if f[1] == "status"])

    def test_quoted_mails_are_not_read_again(self):
        old = f"From: Kim Sample <kim@example.org>\nSent: Monday, 2 February 2026 09:05\nTo: Alex Example\nSubject: Sheet\n\n{SHEET} rev A is approved."
        self.run_on([fx.mail(1, f"Thank you for {SHEET}.\n\n{old}", subject="RE: Sheet")])
        self.brief()
        self.assertEqual(self.facts("<m1@example.com>"), set())

    def test_attachment_names_a_revision(self):
        self.run_on([fx.mail(1, files=[(f"{SHEET}_P02.pdf", "application/pdf", b"x")])])
        self.brief()
        self.assertEqual(self.facts("<m1@example.com>"), {(SHEET, "revision", "P02", "P02")})
        self.assertEqual(self.of("<m1@example.com>")["containers"][0]["found_by"], "attachment")

    def test_replies_do_not_repeat_the_subject(self):
        self.run_on([fx.mail(1, subject=f"{SHEET} rev B for review"), fx.mail(2, "Thanks.", subject=f"RE: {SHEET} rev B for review", reply_to="<m1@example.com>")])
        self.brief()
        self.assertIn((SHEET, "status", "shared", "B"), self.facts("<m1@example.com>"))
        self.assertEqual(self.facts("<m2@example.com>"), set())

    def test_automatic_replies_say_nothing(self):
        self.run_on([fx.mail(1, f"{SHEET} rev B is approved.", subject="Automatic reply: Sheet")])
        self.brief()
        self.assertEqual(self.facts("<m1@example.com>"), set())

    def test_second_run_changes_nothing(self):
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved.")])
        hub = self.dir / "project" / "raw" / "mail"
        reg = self.registry()
        self.brief("--hub-dir", hub, "--context", reg)
        before, sent = self.tree(), (hub / briefs.CONTEXT_FILE).read_bytes()
        self.brief("--hub-dir", hub, "--context", reg)
        self.assertEqual((self.tree(), (hub / briefs.CONTEXT_FILE).read_bytes()), (before, sent))
        self.assertEqual(audit(self.out), [])

    def test_another_plan_in_the_conversation(self):
        for second, want in (("The roof plan A-102 comes next. Rev C is approved.", []), ("Rev C is approved.", ["C", "C"])):
            self.run_on([fx.mail(1, f"About {SHEET}."), fx.mail(2, second, reply_to="<m1@example.com>", subject="RE: Subject 1")], out=self.dir / str(len(want)))
            self.out = self.dir / str(len(want))
            self.brief()
            self.assertEqual([s["revision"] for s in self.of("<m2@example.com>")["statements"]], want)

    def test_first_read_stays(self):
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved.")])
        self.brief()
        seen = self.out / "_briefs" / "seen.json"
        seen.write_text(json.dumps({k: "2026-03-01T00:00:00Z" for k in json.loads(seen.read_text())}))
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved."), fx.mail(2, f"{SHEET} rev D is approved.")])
        self.brief()
        self.assertEqual(self.of("<m1@example.com>")["first_read"], "2026-03-01T00:00:00Z")
        self.assertNotEqual(self.of("<m2@example.com>")["first_read"], "2026-03-01T00:00:00Z")
        for damage in (None, "", '{"a', "[1]", "null", '{"x": 5}'):
            seen.unlink() if damage is None else seen.write_text(damage)
            self.brief()
            self.assertEqual(self.of("<m1@example.com>")["first_read"], "2026-03-01T00:00:00Z", "the briefs hold it too")
            self.assertEqual(audit(self.out), [])
        first = next(i for i, day in json.loads(seen.read_text()).items() if day.startswith("2026-03-01"))
        seen.write_text(json.dumps({**json.loads(seen.read_text()), first: "yesterday"}))
        self.brief()
        self.assertEqual(self.of("<m1@example.com>")["first_read"], "2026-03-01T00:00:00Z", "a bad date does not replace a good one")
        self.run_on([fx.mail(2, f"{SHEET} rev D is approved.")], out=self.dir / "part")
        (self.dir / "part" / "_briefs").mkdir()
        (self.dir / "part" / "_briefs" / "seen.json").write_bytes(seen.read_bytes())
        self.out = self.dir / "part"
        self.brief()
        self.assertEqual(json.loads((self.out / "_briefs" / "seen.json").read_text()).get(first), "2026-03-01T00:00:00Z", "a mail that is not there now keeps its date")

    def test_pages(self):
        reg = registry(self.dir / "p" / "_orchestrator" / "registry.json", {SHEET: {"title": "Ground | floor plan", "status": "shared", "revision": "C",
                                                                                     "revisions": {"C": ("2026-02-01", "")}}})
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved.", subject="a|b [[x]] <img src=x> <!-- x <textarea> ![[y]]"), fx.mail(2, f"About {SHEET}.", subject="`$= z`")])
        self.brief("--context", reg)
        page = (self.out / "_briefs" / "drawings" / f"{SHEET}.md").read_text(encoding="utf-8")
        self.assertIn("status published", page)
        self.assertIn("register: shared", page)
        self.assertNotIn("<img", page)
        self.assertNotIn("<!-- x", page)
        for text in ("<textarea", "![[", "`$="):
            self.assertNotIn(text, page)
        rows = [l for l in page.splitlines() if l.startswith("| 2026")]
        self.assertEqual(len(rows), 2, "a mail that only names the drawing is in the timeline too")
        self.assertEqual({len(re.findall(r"(?<!\\)\|", r)) for r in rows}, {6})
        stem = Path(self.rec("<m1@example.com>")["note"]).stem
        self.assertIn(f"[[{stem}", page)
        self.assertIn(SHEET, (self.out / "_briefs" / "overview.md").read_text(encoding="utf-8"))

    def test_pages_without_mails_go_and_own_files_stay(self):
        self.run_on([fx.mail(1, f"About {SHEET}.")])
        self.brief()
        folder = self.out / "_briefs" / "drawings"
        (folder / "OLD.md").write_text(timeline._signed(["# OLD", "", "a drawing no mail names any more"]), encoding="utf-8")
        (folder / "snapshot March.md").write_text((folder / f"{SHEET}.md").read_text(encoding="utf-8"), encoding="utf-8")
        (folder / "mine.md").write_text("my notes", encoding="utf-8")
        self.brief()
        self.assertEqual({p.name for p in folder.iterdir()}, {f"{SHEET}.md", "mine.md", "snapshot March.md"})

    def test_pages_the_user_wrote_in_are_never_replaced(self):
        self.run_on([fx.mail(1, f"About {SHEET}.")])
        folder = self.out / "_briefs" / "drawings"
        folder.mkdir(parents=True)
        (folder / f"{SHEET}.md").write_text("MY NOTES", encoding="utf-8")
        self.assertIn("Kept: 1 page", self.brief())
        made = folder / f"{SHEET}_2.md"
        (folder / "copy.md").write_text(made.read_text(encoding="utf-8") + "MY REMARKS", encoding="utf-8")
        before = self.tree()
        self.brief()
        self.assertEqual(self.tree(), before)
        self.assertEqual(((folder / f"{SHEET}.md").read_text(encoding="utf-8"), (folder / "copy.md").exists()), ("MY NOTES", True))
        self.assertIn(f"{SHEET}_2", (self.out / "_briefs" / "overview.md").read_text(encoding="utf-8"))

    def test_names_windows_keeps_for_devices(self):
        self.run_on([fx.mail(1, "The sheet COM1 is here.")])
        self.settings(container_pattern="COM1")
        self.brief()
        self.assertEqual([p.name for p in (self.out / "_briefs" / "drawings").iterdir()], ["_COM1.md"])

    def test_init_counts_and_keeps_the_users_file(self):
        reg = registry(self.dir / "p" / "registry.json", {"TGA-101": {}, "TGA-102": {}, "ELT-200": {}})
        self.run_on([fx.mail(1), fx.mail(2, **{"from": ("Pat", "pat@" + "gmail.com")})])
        self.brief("--init", "--context", reg)
        path = self.out / "_briefs" / "settings.json"
        made = json.loads(path.read_text(encoding="utf-8"))
        self.assertRegex("TGA-101", made["container_pattern"])
        self.assertEqual(set(made["parties"]), {"example.com", "example.org"})
        path.write_text(path.read_text(encoding="utf-8").replace('"role": ""', '"role": "client"', 1), encoding="utf-8")
        text = path.read_text(encoding="utf-8")
        self.assertIn("kept", self.brief("--init"))
        self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_wrong_settings_and_files_are_reported(self):
        self.assertIn("convert", self.brief(code=2))
        self.run_on([fx.mail(1)])
        for changes in ({"container_pattern": "("}, {"status_words": {"done": ["x"]}}, {"parties": {"x.com": {"may_approve": "yes"}}}, {"parties": {"x.com": {"may_approve": 0}}},
                        {"schema": "x"}, {"container_pattern": "x*"}):
            self.settings(**changes)
            self.brief(code=2)
        self.settings()
        self.brief("--context", self.dir / "missing.json", code=2)
        (self.dir / "other.json").write_text("{}")
        self.brief("--context", self.dir / "other.json", code=2)
        for entities in ([1], {"a": 1}, [{"key": "container:X", "resolved": [1]}], "abc"):
            (self.dir / "other.json").write_text(json.dumps({"schema": "haparchida.registry/1", "entities": entities}))
            self.brief("--context", self.dir / "other.json", code=2)

    def test_audit_finds_damage(self):
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved.")])
        self.brief()
        path = self.out / "_briefs" / "briefs.jsonl"
        good = path.read_text(encoding="utf-8")
        for damage in (good.replace(self.recs()[0]["id"], "00000000"), '{"mail_id": "x', '{"a": 1}\n', "[1]\n"):
            path.write_text(damage, encoding="utf-8")
            self.assertTrue(any("run brief again" in f for f in audit(self.out)))
            self.brief()
            self.assertEqual((path.read_text(encoding="utf-8"), audit(self.out)), (good, []))
        (self.out / "_briefs" / "seen.json").write_text("[1]\n")
        self.assertTrue(any("seen.json" in f for f in audit(self.out)))


class HubFile(BriefCase):
    FIELDS = {"schema", "kind", "id", "mail_id", "sent", "imported", "applies_from", "from_role", "to_roles", "container", "revision", "key", "value",
              "approver", "read_by"}

    def rows(self, hub):
        return [json.loads(line) for line in (hub / briefs.CONTEXT_FILE).read_text(encoding="utf-8").splitlines()]

    def test_the_common_example(self):
        self.assertEqual(hashlib.sha256(EXAMPLE.read_bytes()).hexdigest(), EXAMPLE_HASH)
        rows = [json.loads(line) for line in EXAMPLE.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(all(set(r) == self.FIELDS for r in rows[1:]))

    def test_no_names_and_no_words_of_the_mail(self):
        hub = self.dir / "project" / "raw" / "mail"
        self.run_on([fx.mail(1, f"Dear Zoe Zebra,\n\n{SHEET} rev C is approved. Call 0171 " + "2345678.", subject=f"Secretword {SHEET}",
                             files=[(f"{SHEET}_C Zebra.pdf", "application/pdf", b"x")])])
        self.settings(parties={"example.com": {"role": "Herr Zebra, Tel. 0171 " + "2345678"}, "example.org": {"role": "Architekt"}})
        self.assertIn("other", self.brief("--hub-dir", hub, "--context", self.registry()))
        rows, text = self.rows(hub), (hub / briefs.CONTEXT_FILE).read_text(encoding="utf-8")
        self.assertGreaterEqual(len(rows), 3)
        self.assertTrue(all(set(r) == self.FIELDS for r in rows[1:]))
        for word in ("Zebra", "Zoe", "Secretword", "Alex", "Kim", "example", "0171", "approved", "Dear", ".md", ".pdf"):
            self.assertNotIn(word, text.replace("outlook_markdown.context", ""))
        self.assertEqual((rows[1]["from_role"], rows[1]["to_roles"]), ("other", ["architect"]))

    def test_roles_come_from_a_closed_list(self):
        for text, want in {"Client": "client", "Bauherr": "client", "Tragwerksplaner": "structural engineer", " Prüfingenieur ": "checking engineer", "": "", "Max Mustermann": "other",
                           "BIM-Manager": "bim manager"}.items():
            self.assertEqual(briefs.role_name(text), want)
        self.assertLessEqual(set(settings.ROLE_NAMES.values()), settings.ROLES)

    def test_only_known_drawings_and_plain_values(self):
        hub = self.dir / "project" / "raw" / "mail"
        self.run_on([fx.mail(1, "Hello.", files=[("Kuendigung-von-Max-Mustermann-wegen-langer-Krankheit_B.pdf", "application/pdf", b"x")]), fx.mail(2, "0049-171-234-56-78-90-12 approved.")])
        self.assertIn("--context", self.brief("--hub-dir", hub, code=2))
        self.assertIn("no drawing yet", self.brief("--hub-dir", hub, "--context", registry(self.dir / "empty.json", {}), code=2))
        self.brief("--hub-dir", hub, "--context", self.registry())
        self.assertEqual(len(self.rows(hub)), 1, "only the summary")
        register = settings.Register(self.registry())
        statement = {"container": SHEET, "revision": "C", "key": "revision", "value": "C", "applies_from": "", "approver": None, "read_by": "ai"}
        mail = {"mail_id": "a", "sent": "2026-03-10T09:00:00Z", "first_read": "2026-03-10T09:00:00Z", "from": {"role": ""}, "to": []}
        for changes, want in (({}, 1), ({"revision": "MUELLER", "value": "MUELLER"}, 0), ({"revision": "0171-" + "2345678", "value": "0171-" + "2345678"}, 0), ({"key": "status", "value": "Zoe"}, 0),
                              ({"key": "status", "value": "shared"}, 1), ({"key": "suitability", "value": "S9"}, 0), ({"container": OTHER}, 0)):
            with self.subTest(**changes):
                rows, left = briefs.context_rows([{**mail, "statements": [{**statement, **changes}]}], register)
                self.assertEqual((len(rows) - 1, left), (want, 1 - want))

    def test_only_drawings_of_the_register(self):
        hub = self.dir / "project" / "raw" / "mail"
        reg = registry(self.dir / "project" / "_orchestrator" / "registry.json", {SHEET: {"revisions": {"C": ("", "")}}})
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved."), fx.mail(2, f"{OTHER} rev C is approved.")])
        out = self.brief("--context", reg, "--hub-dir", hub)
        self.assertEqual({r["container"] for r in self.rows(hub)[1:]}, {SHEET})
        self.assertIn("2 ", out)

    def test_refused_places(self):
        self.run_on([fx.mail(1, f"{SHEET} rev C is approved.")])
        repo = self.dir / "repo"
        (repo / ".git").mkdir(parents=True)
        self.brief("--hub-dir", repo / "raw" / "mail", "--context", self.registry(), code=2)
        self.brief("--hub-dir", self.out / "raw" / "mail", "--context", self.registry(), code=2)
        self.assertFalse((self.out / "_briefs").exists())
        (self.out / "_briefs" / ".git").mkdir(parents=True)
        self.brief(code=2)


if __name__ == "__main__":
    unittest.main()
