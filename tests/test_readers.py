# SPDX-License-Identifier: MIT
"""The readers: the same mail from every format, and damaged, hostile or protected files."""
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from outlook_markdown import readers
from outlook_markdown.model import ArchiveError, Mail, Skipped
from outlook_markdown.readers import common, eml, olm, pst

from . import fixtures as fx


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def read_pst(self, root, password=0):
        path = self.dir / "a.pst"
        path.write_bytes(b"!BDN" + b"\0" * 600)
        fake = fx.FakePypff(root, password)
        with mock.patch.dict(sys.modules, {"pypff": fake}):
            items = list(readers.read(path))
        self.assertTrue(fake.closed)
        return items


class SameMail(Case):
    def test_every_format_gives_the_same_mail(self):
        m = fx.example(cc=[("Jo Müller", "jo@example.net")], reply_to="<a@example.com>", references=["<r@example.com>", "<a@example.com>"],
                       index=bytes(range(1, 28)), html="<p>Hello <b>all</b></p>")
        got = {}
        for name, items in {
            "eml": list(readers.read(fx.write_eml(self.dir / "eml", [m]))), "mbox": list(readers.read(fx.write_mbox(self.dir / "a.mbox", [m]))),
            "olm": [self._loaded(i) for i in readers.read(fx.write_olm(self.dir / "a.olm", [m]))], "pst": self.read_pst(fx.pst_tree([m]))}.items():
            self.assertEqual(len(items), 1, name)
            x = items[0]
            self.assertIsInstance(x, Mail, name)
            got[name] = (x.subject, x.sender, x.to, x.cc, x.message_id, x.in_reply_to, x.references, x.conversation_index, x.topic, x.sent,
                         x.categories, x.html.strip(), [(a.name, a.size, a.mime, a.kind, a.inline) for a in x.attachments])
        self.assertEqual(got["eml"], got["olm"])
        self.assertEqual(got["eml"], got["mbox"])
        self.assertEqual(got["eml"], got["pst"])
        self.assertEqual(got["eml"][1].email, "alex@example.com", "the Exchange address /O=... is not used")

    @staticmethod
    def _loaded(item):
        for a in item.attachments:
            a.load()
        return item


class Detect(Case):
    def test_content_decides(self):
        p = self.dir / "export.dat"
        p.write_bytes(b"!BDN" + b"\0" * 600)
        self.assertEqual(readers.detect(p), "pst")
        self.assertEqual(readers.detect(fx.write_mbox(self.dir / "noending", [fx.example()])), "mbox")

    def test_wrong_files_say_so(self):
        for name, data in (("a.pst", b"nothing"), ("a.olm", b"nothing"), ("a.xyz", b"\x00\x01\x02")):
            (self.dir / name).write_bytes(data)
            with self.assertRaises(ArchiveError):
                readers.detect(self.dir / name)
        with self.assertRaises(ArchiveError):
            readers.detect(self.dir / "missing.olm")

    def test_access_denied_is_reported_and_not_worked_around(self):
        p = self.dir / "a.olm"
        p.write_bytes(b"x")
        with mock.patch.object(Path, "open", side_effect=PermissionError):
            with self.assertRaisesRegex(ArchiveError, "access denied"):
                readers.detect(p)


class Eml(Case):
    def test_encoded_names_and_subjects(self):
        raw = (b"From: =?utf-8?Q?M=C3=BCller=2C_Jo?= <jo@example.com>\r\nTo: a@example.com, \"B, C\" <b@example.com>\r\n"
               b"Subject: =?iso-8859-1?Q?Gr=FC=DFe?=\r\n =?iso-8859-1?Q?_aus?= Bonn\r\nDate: Thu, 15 Jan 2026 10:30:00 +0100\r\n\r\nx")
        m = eml.parse(raw)
        self.assertEqual((m.sender.name, m.sender.email, m.subject), ("Müller, Jo", "jo@example.com", "Grüße aus Bonn"))
        self.assertEqual([p.label for p in m.to], ["a@example.com", "B, C"])
        self.assertEqual(m.sent, fx.at(2026, 1, 15, 9, 30))

    def test_raw_bytes_in_headers_and_unknown_charset(self):
        m = eml.parse("Subject: Grüße\r\nFrom: a@example.com\r\nContent-Type: text/plain; charset=unknown-x\r\n\r\nTür".encode())
        self.assertEqual((m.subject, m.plain), ("Grüße", "Tür"))
        start = time.perf_counter()
        for name in ("punycode!", "puny.code", "Punycode"):
            common.decode_text(b"ab-" + b"c" * 800_000, name)
        self.assertLess(time.perf_counter() - start, 2, "not a character set for mails, and very slow")
        m = eml.parse("Subject: Grüße\r\nFrom: Jo Müller <a@example.com>\r\nContent-Type: multipart/mixed; boundary=b\r\n\r\n"
                      "--b\r\nContent-Type: text/plain\r\nContent-Disposition: attachment; filename=\"Prüfung.txt\"\r\n\r\nx\r\n--b--\r\n".encode("cp1252"))
        self.assertEqual((m.subject, m.sender.name, m.attachments[0].name), ("Grüße", "Jo Müller", "Prüfung.txt"))

    def test_encrypted_reports_and_garbage_are_skipped_with_a_reason(self):
        head = b"From: a@example.com\r\nSubject: x\r\nContent-Type: "
        self.assertEqual(eml.parse(head + b"application/pkcs7-mime; smime-type=enveloped-data\r\n\r\nx").reason, "encrypted")
        self.assertEqual(eml.parse(head + b"multipart/encrypted; boundary=b\r\n\r\n--b--").reason, "encrypted")
        self.assertEqual(eml.parse(head + b"multipart/report; boundary=b\r\n\r\n--b--").reason, "not_mail")
        self.assertEqual(eml.parse(b"\x00\x01garbage").reason, "unreadable")

    def test_attached_mail_and_inline_logo(self):
        msg = (b"From: a@example.com\r\nSubject: x\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=b\r\n\r\n"
               b"--b\r\nContent-Type: text/plain\r\n\r\nBody\r\n--b\r\nContent-Type: image/png; name=logo.png\r\nContent-ID: <1>\r\n\r\nPNG\r\n"
               b"--b\r\nContent-Type: message/rfc822\r\n\r\nSubject: Inner\r\nFrom: c@example.com\r\n\r\nInner text\r\n--b--\r\n")
        m = eml.parse(msg)
        self.assertEqual([(a.name, a.kind, a.inline) for a in m.attachments], [("logo.png", "file", True), ("Inner", "embedded_mail", False)])
        self.assertEqual(m.plain.strip(), "Body", "the text of an attached mail is not the sender's text")

    def test_mbox_keeps_from_lines_in_the_text(self):
        mails = [fx.mail(1, "Line\n\nFrom here on it works.\nEnd"), fx.mail(2, "Second")]
        got = list(readers.read(fx.write_mbox(self.dir / "a.mbox", mails)))
        self.assertEqual([g.plain.strip() for g in got], ["Line\n\nFrom here on it works.\nEnd", "Second"])

    def test_apple_mail_mbox_folder(self):
        (self.dir / "Project.mbox").mkdir()
        fx.write_mbox(self.dir / "Project.mbox" / "mbox", [fx.mail(1)])
        self.assertEqual([m.folder for m in readers.read(self.dir / "Project.mbox")], ["Project"])


    def mixed(self, *parts, kind="mixed"):
        raw = f"From: a@example.com\r\nSubject: s\r\nMIME-Version: 1.0\r\nContent-Type: multipart/{kind}; boundary=b\r\n\r\n"
        return eml.parse((raw + "".join(f"--b\r\nContent-Type: {t}\r\n\r\n{x}\r\n" for t, x in parts) + "--b--\r\n").encode())

    def test_message_and_footer_in_different_formats(self):
        m = self.mixed(("text/plain", "Stop the works today."), ("text/html", "<p>Confidential</p>"))
        self.assertEqual([(p.strip(), h.strip()) for p, h in m.texts], [("Stop the works today.", ""), ("", "<p>Confidential</p>")])
        m = self.mixed(("text/plain", "Text"), ("text/html", "<p>Text</p>"), kind="alternative")
        self.assertEqual((m.texts, m.plain.strip(), m.html.strip()), ([], "Text", "<p>Text</p>"))
        m = self.mixed(("multipart/alternative; boundary=c", "--c\r\nContent-Type: text/plain\r\n\r\nA\r\n--c\r\nContent-Type: text/html\r\n\r\n<p>A</p>\r\n--c--"),
                       ("text/plain", "Footer"))
        self.assertEqual([(p.strip(), h.strip()) for p, h in m.texts], [("A", "<p>A</p>"), ("Footer", "")])

    def test_character_sets_with_a_wider_windows_version(self):
        def read(charset, raw):
            return eml.parse(f"From: a@example.com\r\nContent-Type: text/plain; charset={charset}\r\n\r\n".encode() + raw).plain
        self.assertEqual(read("iso-8859-1", b"5 \x80 \x93x\x94"), "5 € “x”")
        self.assertEqual(read("ks_c_5601-1987", "똠방각하".encode("cp949")), "똠방각하")
        self.assertEqual(read("us-ascii", b"T\xfcr"), "Tür")
        self.assertEqual(read("undefined", b"abc"), "abc")

    def test_impossible_dates_are_no_dates(self):
        for year in ("9999", "1969"):
            self.assertIsNone(eml.parse(f"From: a@example.com\r\nDate: 31 Dec {year} 23:59:59 +0000\r\n\r\nx".encode()).sent)

    def test_mbox_sentence_that_starts_with_from(self):
        p = self.dir / "a.mbox"
        p.write_bytes(b"From a Thu Jan 1 00:00:00 2026\nFrom: a@b.c\nSubject: s\n\nHello\n\nFrom tomorrow on the site is closed.\nBye\n\n"
                      b"From a Thu Jan 1 00:00:00 2026\nFrom: a@b.c\nSubject: t\n\nTwo\n")
        self.assertEqual([m.plain.strip() for m in readers.read(p)], ["Hello\n\nFrom tomorrow on the site is closed.\nBye", "Two"])

    def test_other_files_in_a_folder_are_counted(self):
        fx.write_eml(self.dir / "m", [fx.mail(1)])
        (self.dir / "m" / "x.msg").write_bytes(b"x")
        (self.dir / "m" / "l.eml").symlink_to(self.dir / "m" / "Inbox" / "0000.eml")
        items = list(readers.read(self.dir / "m"))
        self.assertEqual(sorted(i.detail for i in items if isinstance(i, Skipped)), [".msg", "link to another file"])


class Olm(Case):
    def test_folders_drafts_and_meetings(self):
        meeting = fx.olm_xml(fx.mail(9)).replace("<OPFMessageIsCalendarMessage>0", "<OPFMessageIsCalendarMessage>1")
        path = fx.write_olm(self.dir / "a.olm", [fx.mail(1, folder="Project/Deep")],
                            [("Local/com.microsoft.__Messages/Inbox/message_00009.xml", meeting)])
        items = list(readers.read(path))
        self.assertEqual([getattr(i, "folder") for i in items], ["Project/Deep", "Inbox"])
        self.assertEqual((items[1].reason, items[1].detail), ("not_mail", "meeting item"))

    def test_control_characters_are_repaired_and_reported(self):
        bad = fx.olm_xml(fx.mail(1, "Before AFTER")).replace("Before ", "Before &#x1F;\x0b")
        path = fx.write_olm(self.dir / "a.olm", [], [("Local/com.microsoft.__Messages/Inbox/message_00001.xml", bad)])
        m = list(readers.read(path))[0]
        self.assertEqual((m.plain, m.warnings), ("Before AFTER", ["repaired_xml"]))

    def test_entities_are_refused(self):
        bomb = ('<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;"><!ENTITY c SYSTEM "file:///etc/passwd">]>'
                "<emails><email><OPFMessageCopyBody>&b;&c;</OPFMessageCopyBody></email></emails>")
        path = fx.write_olm(self.dir / "a.olm", [fx.mail(1)], [("Local/com.microsoft.__Messages/Inbox/message_00002.xml", bomb)])
        items = list(readers.read(path))
        self.assertIsInstance(items[0], Mail)
        self.assertEqual((items[1].reason, items[1].detail), ("unreadable", "document type in XML"))

    def test_attachment_paths_stay_inside_the_archive(self):
        m = fx.mail(1, files=[("x.txt", "text/plain", b"x")])
        xml = fx.olm_xml(m, ["../../../../etc/passwd"])
        path = fx.write_olm(self.dir / "a.olm", [], [("Local/com.microsoft.__Messages/Inbox/message_00001.xml", xml)])
        a = list(readers.read(path))[0].attachments[0]
        self.assertEqual((a.load, a.problem), (None, "content is not in the archive"))

    def test_oversized_mail_is_left_out_with_a_reason(self):
        path = fx.write_olm(self.dir / "a.olm", [fx.mail(1, "x" * 5000)])
        with mock.patch.object(olm, "MAX_ITEM_BYTES", 1000):
            self.assertEqual([i.reason for i in readers.read(path)], ["too_large"])

    def test_encrypted_archive_is_refused(self):
        path = fx.write_olm(self.dir / "a.olm", [fx.mail(1)])
        raw = bytearray(path.read_bytes())
        for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            at = raw.find(signature)
            while at >= 0:
                raw[at + offset] |= 1
                at = raw.find(signature, at + 4)
        path.write_bytes(raw)
        with self.assertRaisesRegex(ArchiveError, "encrypted"):
            list(readers.read(path))

    def test_other_zip_files_are_refused(self):
        with zipfile.ZipFile(self.dir / "a.zip", "w") as z:
            z.writestr("readme.txt", "x")
        with self.assertRaisesRegex(ArchiveError, "not an Outlook"):
            list(readers.read(self.dir / "a.zip"))


class Pst(Case):
    def test_password_is_refused(self):
        with self.assertRaisesRegex(ArchiveError, "password"):
            self.read_pst(fx.pst_tree([fx.mail(1)]), password=0x1234)
        self.assertEqual(len(self.read_pst(fx.pst_tree([fx.mail(1)]), password=0xFFFFFFFF)), 1, "the value .ost files use for 'none'")

    def test_unreadable_password_field_counts_as_protected(self):
        with mock.patch.object(fx.Entry, "data", property(lambda self: (_ for _ in ()).throw(OSError()))):
            with self.assertRaisesRegex(ArchiveError, "password"):
                self.read_pst(fx.pst_tree([fx.mail(1)]), password=5)

    def test_missing_library_says_what_to_install(self):
        path = self.dir / "a.pst"
        path.write_bytes(b"!BDN" + b"\0" * 600)
        with mock.patch.dict(sys.modules, {"pypff": None}):
            with self.assertRaisesRegex(ArchiveError, "pip install libpff-python"):
                list(readers.read(path))

    def test_one_damaged_mail_does_not_hide_the_others(self):
        items = self.read_pst(fx.pst_tree([fx.mail(1), fx.mail(2), fx.mail(3)], damaged=[1]))
        self.assertEqual([type(i) for i in items], [Mail, Skipped, Mail])
        self.assertEqual(items[1].reason, "unreadable")

    def test_other_item_classes(self):
        kinds = ["IPM.Contact", "IPM.Appointment", "IPM.Schedule.Meeting.Request", "REPORT.IPM.Note.NDR", "IPM.Note.SMIME", "IPM.Note.Custom"]
        items = self.read_pst(fx.pst_tree([fx.mail(n, **{"class": k}) for n, k in enumerate(kinds)]))
        self.assertEqual([getattr(i, "detail", "mail") for i in items],
                         ["contact", "meeting item", "meeting item", "delivery or read report", "S/MIME", "mail"])

    def test_headers_fill_missing_properties(self):
        m = fx.mail(1, id="", headers="Message-ID: <h@example.com>\r\nIn-Reply-To: <p@example.com>\r\nReferences: <r@example.com> <p@example.com>\r\n")
        got = self.read_pst(fx.pst_tree([m]))[0]
        self.assertEqual((got.message_id, got.in_reply_to, got.references), ("<h@example.com>", "<p@example.com>", ["<r@example.com>", "<p@example.com>"]))

    def test_rtf_body_and_attached_mail(self):
        m = fx.mail(1, "", rtf=rb"{\rtf1 Text}", files=[("Inner mail", "embedded_mail", b"")])
        got = self.read_pst(fx.pst_tree([m]))[0]
        self.assertEqual((got.rtf, got.attachments[0].kind, got.attachments[0].load), (rb"{\rtf1 Text}", "embedded_mail", None))

    def test_string_list(self):
        self.assertEqual(pst.string_list(fx.Entry(1, ["Grün", "B"]).data), ["Grün", "B"])
        for broken in (b"", b"\xff" * 8, b"\x02\x00\x00\x00\x00"):
            self.assertEqual(pst.string_list(broken), [])


class Common(unittest.TestCase):
    def test_message_ids(self):
        self.assertEqual(common.message_id("a@b"), "<a@b>")
        self.assertEqual(common.message_id(" <a@\r\n b> (x)"), "<a@b>")
        self.assertEqual(common.message_id(""), "")
        self.assertEqual(common.message_ids("<a@b>\r\n <c@d><a@b>"), ["<a@b>", "<c@d>"])
        self.assertEqual(common.message_ids("a@b c@d"), ["<a@b>", "<c@d>"])
        self.assertEqual(common.message_ids("your mail of Monday"), [])

    def test_placeholder_dates(self):
        self.assertIsNone(common.plausible(fx.at(1601, 1, 1)))
        self.assertIsNone(common.plausible(fx.at(4501, 1, 1)))
        self.assertIsNone(common.parse_date("not a date"))


if __name__ == "__main__":
    unittest.main()
