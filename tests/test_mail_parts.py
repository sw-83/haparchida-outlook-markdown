# SPDX-License-Identifier: MIT
"""mail_parts.py with invented texts: mail client formats, false friends, roles, links."""
import unittest

from outlook_markdown import mail_parts as mp

OUTLOOK_DE = """Hallo Lena,

passt so.

Von: Dr. Lena Vogt <l.vogt@planung.example.org>
Gesendet: Montag, 5. Oktober 2026 09:12
An: Alex Morgan <alex.morgan@example.com>
Cc: Kim Becker <kim.becker@example.com>; Jonas Weber
<jonas.weber@example.com>
Betreff: Fassade Ostseite

Sehr geehrter Herr Morgan,
bitte prüfen Sie den Plan."""

OUTLOOK_EN = """Fine with me.

From: Jonas Weber <jonas.weber@example.com>
Sent: Tuesday, October 20, 2026 9:00 AM
To: Alex Morgan <alex.morgan@example.com>
Subject: Licence renewal

Please send the list."""

GMAIL_WRAPPED = """Danke!

Am Mo., 5. Okt. 2026 um 09:12 Uhr schrieb Dr. Lena Vogt <
l.vogt@planung.example.org>:

> Anbei der Plan.
> Bitte prüfen."""

APPLE_FORWARD = """Zur Info.

Anfang der weitergeleiteten Nachricht:

Von: Tom Fischer <t.fischer@bauherr.example.net>
Betreff: Tür T30
Datum: 27. Oktober 2026 um 13:15:00 MEZ
An: Alex Morgan <alex.morgan@example.com>

Können Sie das bitte prüfen?"""

CHAIN = """Vierte Antwort.

Von: C <c@example.org>
Gesendet: Dienstag, 6. Oktober 2026 12:00
An: D <d@example.org>
Betreff: AW: Thema

Dritte Antwort.

Von: B <b@example.org>
Gesendet: Dienstag, 6. Oktober 2026 11:00
An: C <c@example.org>
Betreff: AW: Thema

Zweite Antwort.

Von: A <a@example.org>
Gesendet: Dienstag, 6. Oktober 2026 10:00
An: B <b@example.org>
Betreff: Thema

Erste Nachricht."""


class Parsing(unittest.TestCase):
    def test_outlook_german(self):
        p = mp.parse_body(OUTLOOK_DE)
        self.assertEqual(p["own"], "Hallo Lena,\n\npasst so.")
        self.assertEqual(len(p["segments"]), 1)
        s = p["segments"][0]
        self.assertIn("l.vogt@", s["from"])
        self.assertIn("jonas.weber@", s["cc"], "a wrapped recipient list stays in its field")
        self.assertEqual(s["subject"], "Fassade Ostseite")
        self.assertIn("bitte prüfen", s["text"])

    def test_outlook_english(self):
        p = mp.parse_body(OUTLOOK_EN)
        self.assertEqual(p["own"], "Fine with me.")
        self.assertEqual(p["segments"][0]["text"], "Please send the list.")

    def test_gmail_attribution_wrapped_over_two_lines(self):
        p = mp.parse_body(GMAIL_WRAPPED)
        self.assertEqual(p["own"], "Danke!")
        self.assertEqual(p["marker"], "attribution")
        self.assertEqual(p["segments"][0]["text"], "Anbei der Plan.\nBitte prüfen.")

    def test_apple_forward(self):
        p = mp.parse_body(APPLE_FORWARD)
        self.assertEqual(p["own"], "Zur Info.")
        self.assertEqual(p["segments"][0]["kind"], "forward")
        self.assertIn("t.fischer@", p["segments"][0]["from"])

    def test_chain_of_four_gives_three_earlier_mails(self):
        p = mp.parse_body(CHAIN)
        self.assertEqual(p["own"], "Vierte Antwort.")
        self.assertEqual([s["text"] for s in p["segments"]], ["Dritte Antwort.", "Zweite Antwort.", "Erste Nachricht."])

    def test_french_and_korean_headers(self):
        fr = "Ok.\n\nDe : Marie\nEnvoyé : lundi 5 octobre 2026 09:12\nÀ : Alex\nObjet : Plan\n\nTexte."
        ko = "확인했습니다.\n\n보낸 사람: 김\n보낸 날짜: 2026-10-05 09:12\n받는 사람: 박\n제목: 도면\n\n내용"
        self.assertEqual(mp.parse_body(fr)["own"], "Ok.")
        self.assertEqual(mp.parse_body(ko)["own"], "확인했습니다.")

    def test_outlook_web_line_before_the_header(self):
        p = mp.parse_body("Ja.\n\n" + "_" * 32 + "\nVon: X\nGesendet: 05.10.2026\nAn: Y\nBetreff: Z\n\nText.")
        self.assertEqual(p["own"], "Ja.")
        self.assertEqual(p["segments"][0]["text"], "Text.")

    def test_forward_without_comment_has_empty_own_text(self):
        p = mp.parse_body("-------- Weitergeleitete Nachricht --------\nVon: X\nDatum: 05.10.2026\nAn: Y\nBetreff: Z\n\nInhalt.")
        self.assertEqual(p["own"], "")
        self.assertEqual(p["segments"][0]["text"], "Inhalt.")

    def test_answers_between_quoted_lines_are_own_text(self):
        p = mp.parse_body("Siehe unten.\n\nAm 05.10.2026 um 09:12 schrieb Lena:\n> Punkt eins?\nJa, erledigt.\n> Punkt zwei?\nNein, noch offen.")
        self.assertIn("Ja, erledigt.", p["own"])
        self.assertIn("Nein, noch offen.", p["own"])
        self.assertEqual(p["segments"][0]["text"], "Punkt eins?\nPunkt zwei?")

    def test_false_friends_are_not_headers(self):
        for text in ("Plaene: 5, davon: 3 neu.\nRest bleibt.",
                     "Unsere Zeiten:\nVon: 8-17 Uhr\nAn: Werktagen\nDanke.",
                     "Hallo,\nVon meinem iPhone gesendet",
                     "Betreff: Angebot\nDer Preis steht.",
                     "A: ja\nB: nein\nC: vielleicht",
                     "Er schrieb: das geht nicht."):
            p = mp.parse_body(text)
            self.assertEqual(p["segments"], [], text)
            self.assertEqual(p["own"], text.strip())

    def test_signature_line_of_underscores_is_no_quote(self):
        p = mp.parse_body("Text.\n" + "_" * 30 + "\nFirma GmbH")
        self.assertEqual(p["segments"], [])

    def test_quoted_header_inside_gt_quoting(self):
        p = mp.parse_body("Ja.\n\n> Von: A\n> Gesendet: 05.10.2026\n> An: B\n> Betreff: C\n>\n> Inhalt.")
        self.assertEqual(p["own"], "Ja.")
        self.assertEqual(p["segments"][0]["subject"], "C")
        self.assertEqual(p["segments"][0]["text"], "Inhalt.")

    def test_dates(self):
        self.assertEqual(mp.parse_date("Montag, 5. Oktober 2026 09:12"), "2026-10-05")
        self.assertEqual(mp.parse_date("Tuesday, October 20, 2026 9:00 AM"), "2026-10-20")
        self.assertEqual(mp.parse_date("05.10.2026 09:12"), "2026-10-05")
        self.assertEqual(mp.parse_date("27. März 2026"), "2026-03-27")
        self.assertEqual(mp.parse_date("Am Mo., 5. Okt. 2026 um 09:12"), "2026-10-05")
        self.assertEqual(mp.parse_date("irgendwann"), "")


def role(body="Text", **rec):
    rec.setdefault("subject", "Thema")
    return mp.classify(rec, mp.parse_body(body))


ROOT = "01" + "ab" * 21                      # 22 bytes = 44 hex: first mail of a conversation


class Roles(unittest.TestCase):
    def test_new_mail(self):
        self.assertEqual(role(conversation_index=ROOT)["role"], "new")

    def test_reply_with_changed_subject_is_a_reply(self):
        r = role(OUTLOOK_DE, subject="Ganz neuer Titel", in_reply_to="<a@b>", conversation_index=ROOT + "ff" * 5)
        self.assertEqual(r["role"], "reply")
        self.assertIn("no prefix", r["conflict"])

    def test_aw_on_a_new_topic_is_new(self):
        r = role("Neues Thema.", subject="AW: Alte Sache", conversation_index=ROOT)
        self.assertEqual(r["role"], "new")
        self.assertIn("subject says reply", r["conflict"])

    def test_without_identifiers_the_subject_decides(self):
        self.assertEqual(role("Text", subject="AW: Thema")["role"], "reply")

    def test_forward_with_and_without_comment(self):
        self.assertEqual(role(APPLE_FORWARD, subject="Tür T30")["role"], "forward_with_comment")
        bare = "-----Weitergeleitete Nachricht-----\nVon: X\nDatum: 05.10.2026\nAn: Y\nBetreff: Z\n\nInhalt."
        self.assertEqual(role(bare, subject="WG: Z")["role"], "forward")
        self.assertEqual(role(OUTLOOK_DE, subject="WG: Fassade")["role"], "forward_with_comment")

    def test_prefixes_in_several_forms(self):
        self.assertEqual(mp.subject_family("AW: WG: Plan"), "reply")
        self.assertEqual(mp.subject_family("Fwd: Plan"), "forward")
        self.assertEqual(mp.subject_family("[EXTERN] WG: Plan"), "forward")
        self.assertEqual(mp.subject_family("RE[2]: Plan"), "reply")
        self.assertEqual(mp.subject_family("Software: Update"), "none")

    def test_automatic_and_system_mail(self):
        self.assertEqual(role(subject="Automatische Antwort: Plan")["role"], "auto_reply")
        self.assertEqual(role(subject="Out of Office: Plan")["role"], "auto_reply")
        self.assertEqual(role(subject="[Ticket#2026] Update")["role"], "notification")
        self.assertEqual(role(subject="Info", **{"from": "Portal <noreply@system.example.org>"})["role"], "notification")
        self.assertEqual(role(subject="Kim hat eine Nachricht gesendet.")["role"], "notification")

    def test_meeting(self):
        self.assertEqual(role(item_type="meeting_request")["role"], "meeting")

    def test_depth(self):
        self.assertEqual(mp.conversation_depth(ROOT), 0)
        self.assertEqual(mp.conversation_depth(ROOT + "ff" * 10), 2)
        self.assertIsNone(mp.conversation_depth(""))

    def test_unknown_header_shapes_show_labels_only(self):
        shapes = mp.unknown_shapes("Absendung: geheim\nEmpfang: geheim\nThema: geheim\nText.")
        self.assertEqual(shapes, ["absendung / empfang / thema"])


class MainText(unittest.TestCase):
    def test_signature_after_closing_goes_postscript_stays(self):
        text = "Bitte prüfen.\n\nMit freundlichen Grüßen\nDr. Lena Vogt\nPlanungsbüro Vogt\nTel. 0123\n\nP.S. Bitte auch Achse 4."
        out = mp.main_text(text)
        self.assertNotIn("Tel. 0123", out)
        self.assertIn("P.S. Bitte auch Achse 4.", out)
        self.assertIn("Bitte prüfen.", out)

    def test_real_text_after_a_greeting_word_stays(self):
        text = "Viele Grüße an alle im Büro.\nKönnen wir morgen über den Plan für die Fassade sprechen, oder passt es erst am Freitag besser für euch alle?"
        self.assertEqual(mp.main_text(text), text)

    def test_device_footer_and_known_boilerplate_only_at_the_end(self):
        known = {mp.norm_text("Hinweis: Diese Mail ist nur für den Empfänger bestimmt")}
        text = "Hinweis: Diese Mail ist nur für den Empfänger bestimmt\nInhalt.\n\nHinweis: Diese Mail ist nur für den Empfänger bestimmt\nVon meinem iPhone gesendet"
        self.assertEqual(mp.main_text(text, known), "Hinweis: Diese Mail ist nur für den Empfänger bestimmt\nInhalt.")

    def test_never_empties_a_mail(self):
        self.assertEqual(mp.main_text("Mit freundlichen Grüßen\nLena"), "Mit freundlichen Grüßen\nLena")

    def test_boilerplate_is_learned_per_sender(self):
        mails = [{"from_id": "a@x.example", "body_new": f"Inhalt {i}\nFirma Muster GmbH, Musterstraße 1"} for i in range(5)]
        learned = mp.learn_boilerplate(mails)
        self.assertIn(mp.norm_text("Firma Muster GmbH, Musterstraße 1"), learned["sender"]["a@x.example"])


def mail(uid, own="", when="2026-10-01T10:00:00", thread="T", quoted="", **kw):
    body = own + ("\n\n" + quoted if quoted else "")
    parsed = mp.parse_body(body)
    m = {"uid": uid, "message_id": f"<{uid}@x>", "thread_id": thread, "date": when, "sort_key": when, "from_id": kw.pop("sender", "a@x.example"),
         "body_new": parsed["own"], "segments": parsed["segments"], "category": "work", "role": kw.pop("role", "reply"), **kw}
    return m


def header(sender, day, subject="Thema"):
    return f"Von: {sender}\nGesendet: {day}\nAn: X\nBetreff: {subject}\n\n"


LONG_A = "Die Anschlussdetails an der Attika müssen bis zum nächsten Termin mit dem Fachplaner abgestimmt werden, sonst verschiebt sich die Freigabe."
LONG_B = "Das Protokoll der letzten Besprechung liegt bei, die offenen Punkte sind in Abschnitt drei aufgeführt und mit Terminen versehen."


class Links(unittest.TestCase):
    def test_exact_parent_by_in_reply_to(self):
        a, b = mail("a", LONG_A), mail("b", "Ok.", "2026-10-02T10:00:00", in_reply_to="<a@x>")
        mp.link_mails([a, b])
        self.assertEqual((b["reply_to_uid"], b["link_source"]), ("a", "in_reply_to"))

    def test_nearest_ancestor_by_references_when_parent_is_missing(self):
        a = mail("a", LONG_A)
        c = mail("c", "Ok.", "2026-10-03T10:00:00", in_reply_to="<missing@x>", references=["<a@x>", "<missing@x>"])
        mp.link_mails([a, c])
        self.assertEqual((c["reply_to_uid"], c["link_source"]), ("a", "references"))

    def test_conversation_index_without_any_header(self):
        a = mail("a", LONG_A, conversation_index=ROOT)
        c = mail("c", "Ok.", "2026-10-03T10:00:00", conversation_index=ROOT + "aa" * 5 + "bb" * 5)
        mp.link_mails([a, c])
        self.assertEqual((c["reply_to_uid"], c["link_source"]), ("a", "conversation_index"))

    def test_short_quote_never_links_to_another_thread(self):
        other = mail("o", "Vielen Dank!", thread="OTHER")
        b = mail("b", "Gern.", "2026-10-02T10:00:00", thread="T", quoted=header("A", "01.10.2026 10:00") + "Vielen Dank!")
        history, _ = mp.link_mails([other, b])
        self.assertEqual((b["reply_to_uid"], b["link_source"]), ("", ""))
        self.assertNotIn("o", b["quotes"])
        self.assertEqual([h["id"] for h in history], b["quotes"])

    def test_short_quote_links_inside_its_own_thread(self):
        a = mail("a", "Vielen Dank!")
        b = mail("b", "Gern.", "2026-10-02T10:00:00", quoted=header("A", "01.10.2026 10:00") + "Vielen Dank!")
        mp.link_mails([a, b])
        self.assertEqual((b["reply_to_uid"], b["link_source"]), ("a", "quoted_text"))

    def test_short_history_is_kept_apart_per_thread(self):
        q = header("A", "01.10.2026 10:00") + "Vielen Dank!"
        b = mail("b", "Gern.", "2026-10-02T10:00:00", thread="T1", quoted=q)
        c = mail("c", "Gern.", "2026-10-02T11:00:00", thread="T2", quoted=q)
        d = mail("d", "Ja.", "2026-10-02T12:00:00", thread="T2", quoted=q)
        history, _ = mp.link_mails([b, c, d])
        self.assertEqual(sorted(len(h["seen_in"]) for h in history), [1, 2])
        self.assertNotEqual(b["quotes"], c["quotes"])
        self.assertEqual(c["quotes"], d["quotes"])

    def test_long_quote_still_links_across_threads(self):
        a = mail("a", LONG_A, thread="OTHER")
        b = mail("b", "Zur Info.", "2026-10-02T10:00:00", thread="T", quoted=header("A", "01.10.2026 10:00") + LONG_A)
        mp.link_mails([a, b])
        self.assertEqual(b["quotes"], ["a"])

    def test_answer_typed_into_a_short_mail(self):
        short = "Sind die Details schon fertig? Bitte kurz antworten."
        a = mail("a", short)
        b = mail("b", "Siehe unten.", "2026-10-02T10:00:00", in_reply_to="<a@x>",
                 quoted=header("A", "01.10.2026 10:00") + "Sind die Details schon fertig?\nJa, seit gestern im Plan\nBitte kurz antworten.")
        history, stats = mp.link_mails([a, b])
        self.assertEqual(history, [])
        self.assertEqual(b["quotes"], ["a"])
        self.assertEqual(b["inline_added"], ["Ja, seit gestern im Plan"])

    def test_answer_typed_under_a_three_word_mail(self):
        a = mail("a", "Antworten siehe unten.")
        b = mail("b", "Danke.", "2026-10-02T10:00:00", in_reply_to="<a@x>",
                 quoted=header("A", "01.10.2026 10:00") + "Antworten siehe unten.\nDas Gefälle ist geklärt worden\n\nGruß\nAnna\nBüro")
        history, _ = mp.link_mails([a, b])
        self.assertEqual((history, b["quotes"]), ([], ["a"]))
        self.assertEqual(b["inline_added"], ["Das Gefälle ist geklärt worden"])

    def test_answer_typed_into_a_forward_without_comment(self):
        a = mail("a", LONG_A)
        f = mail("f", "", "2026-10-02T10:00:00", role="forward", in_reply_to="<a@x>",
                 quoted=header("A", "01.10.2026 10:00") + LONG_A)
        first, rest = LONG_A.split(", ", 1)
        b = mail("b", "Siehe unten.", "2026-10-03T10:00:00", in_reply_to="<f@x>",
                 quoted=header("A", "01.10.2026 10:00") + first + ",\nDas ist schon erledigt worden\n" + rest)
        history, _ = mp.link_mails([a, f, b])
        self.assertEqual(history, [])
        self.assertEqual(b["inline_added"], ["Das ist schon erledigt worden"])
        self.assertEqual(b["reply_to_uid"], "f")

    def test_answer_is_credited_once_not_to_later_replies(self):
        a = mail("a", LONG_A)
        first, rest = LONG_A.split(", ", 1)
        copy = header("A", "01.10.2026 10:00") + first + ",\nDas ist schon erledigt worden\n" + rest
        b = mail("b", "Siehe unten bitte.", "2026-10-02T10:00:00", in_reply_to="<a@x>", quoted=copy)
        c = mail("c", "Verstanden.", "2026-10-03T10:00:00", in_reply_to="<b@x>",
                 quoted=header("B", "02.10.2026 10:00") + "Siehe unten bitte.\n\n" + copy)
        history, _ = mp.link_mails([a, b, c])
        self.assertEqual(history, [], "the copy inside the copy is still mail a")
        self.assertEqual(b["inline_added"], ["Das ist schon erledigt worden"])
        self.assertEqual(c["inline_added"], [])
        self.assertEqual(c["quotes"], ["b", "a"])

    def test_lost_parent_is_not_mistaken_for_answers(self):
        first, rest = LONG_A.split(", ", 1)
        lost = first + ",\nDiese Zeile hat der verlorene Absender geschrieben\n" + rest
        a = mail("a", LONG_A)
        b = mail("b", "Ok.", "2026-10-02T10:00:00", in_reply_to="<lost@x>", references=["<a@x>", "<lost@x>"],
                 quoted=header("Tom Fischer", "02.10.2026 09:00") + lost)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(b["inline_added"], [], "the words of a lost mail are not the sender's own")
        self.assertEqual(len(history), 1)
        self.assertIn("verlorene Absender", history[0]["text"])
        self.assertEqual((b["reply_to_uid"], b["link_source"]), ("a", "references"))

    def test_lost_parent_of_the_same_sender_on_the_same_day(self):
        first, rest = LONG_A.split(", ", 1)
        a = mail("a", LONG_A)
        b = mail("b", "Ok.", "2026-10-01T12:00:00", in_reply_to="<lost@x>", references=["<a@x>", "<lost@x>"],
                 quoted=header("A", "01.10.2026 11:00") + first + ",\nDiese Zeile stammt aus der verlorenen Mail\n" + rest)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(b["inline_added"], [])
        self.assertEqual(len(history), 1, "the identifiers show a mail is missing, so the text is kept")

    def test_part_after_a_lost_mail_is_the_nearest_ancestor(self):
        first, rest = LONG_A.split(", ", 1)
        a = mail("a", LONG_A)
        b = mail("b", "Ok.", "2026-10-03T10:00:00", in_reply_to="<lost@x>", references=["<a@x>", "<lost@x>"],
                 quoted=header("Tom Fischer", "02.10.2026 09:00") + LONG_B + "\n\n"
                 + header("A", "01.10.2026 10:00") + first + ",\nEine Zeile der verlorenen Mail im Zitat\n" + rest)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(len(history), 1, "the lost mail only")
        self.assertIn("a", b["quotes"])
        self.assertEqual(b["inline_added"], [])

    def test_quoted_date_must_fit_the_expected_mail(self):
        first, rest = LONG_A.split(", ", 1)
        a = mail("a", LONG_A)
        b = mail("b", "Ok.", "2026-10-20T10:00:00", in_reply_to="<a@x>",
                 quoted=header("A", "19.10.2026 10:00") + first + ",\nGanz neue Zeile im Text hier\n" + rest)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(len(history), 1, "another date: not this mail")
        self.assertEqual(b["inline_added"], [])

    def test_long_quote_is_not_swallowed_by_a_short_mail(self):
        a = mail("a", "Bitte prüfen Sie das Detail bis Freitag.")
        lost = "Bitte prüfen Sie das Detail bis Freitag. " + LONG_A
        b = mail("b", "Ok.", "2026-10-01T12:00:00", quoted=header("A", "01.10.2026 10:00") + lost)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(len(history), 1, "the longer text must survive")
        self.assertIn(LONG_A[:40], history[0]["text"])

    def test_known_parent_does_not_swallow_a_different_text(self):
        a = mail("a", "Bitte prüfen Sie das Detail bis Freitag.")
        other = "Bitte prüfen Sie das Detail bis Freitag.\n" + "\n".join((LONG_A + ", " + LONG_B).split(", "))
        b = mail("b", "Ok.", "2026-10-02T10:00:00", in_reply_to="<a@x>", quoted=header("A", "01.10.2026 10:00") + other)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(b["inline_added"], [], "too much new text for an answer inside a quote")
        self.assertEqual(len(history), 1, "so it stays as an earlier mail, nothing is dropped")
        self.assertEqual(b["reply_to_uid"], "a", "the identifier still holds")

    def test_quoted_sender_must_fit_for_a_loose_match(self):
        first, rest = LONG_A.split(", ", 1)
        a = mail("a", LONG_A, **{"from": "Anna Becker <anna@x.example>", "from_id": "anna@x.example"})
        copy = "Von: Tom Fischer\nGesendet: 01.10.2026 10:00\nAn: Anna\nBetreff: Thema\n\n" + first + ",\nGanz andere Zeile im Text\n" + rest
        b = mail("b", "Ok.", "2026-10-01T12:00:00", quoted=copy)
        history, _ = mp.link_mails([a, b])
        self.assertEqual(len(history), 1, "another sender: not the same mail")

    def test_share_copied_survives_inserted_lines(self):
        a = "eins zwei drei vier fünf sechs sieben acht"
        b = "eins zwei drei vier neue worte hier fünf sechs sieben acht"
        self.assertEqual(mp.share_copied(a, b), 1.0)
        self.assertEqual(mp.share_copied("ok danke", "ok danke"), 1.0)
        self.assertEqual(mp.share_copied("", "ok danke"), 0.0)
        self.assertLess(mp.share_copied("eins zwei drei vier", "vier drei zwei eins"), 0.5)

    def test_same_sender_is_lenient(self):
        m = {"from": "Lena Vogt <l.vogt@planung.example.org>", "from_id": "l.vogt@planung.example.org"}
        self.assertTrue(mp.same_sender("", m))
        self.assertTrue(mp.same_sender("Vogt, Lena", m))
        self.assertTrue(mp.same_sender("l.vogt@planung.example.org", m))
        self.assertFalse(mp.same_sender("Tom Fischer", m))
        self.assertFalse(mp.same_sender("Tom <t@planung.example.org>", m), "the same company is not the same person")

    def test_circular_identifiers_do_not_hang(self):
        a = mail("a", "", in_reply_to="<b@x>")
        b = mail("b", "", "2026-10-02T10:00:00", in_reply_to="<a@x>")
        c = mail("c", "Ok.", "2026-10-03T10:00:00", in_reply_to="<b@x>", quoted=header("A", "01.10.2026 10:00") + LONG_A)
        history, _ = mp.link_mails([a, b, c])
        self.assertEqual(len(history), 1)

    def test_quoted_text_links_when_no_identifier_helps(self):
        a = mail("a", LONG_A)
        b = mail("b", "Passt.", "2026-10-02T10:00:00", quoted=header("A", "01.10.2026 10:00") + LONG_A)
        history, stats = mp.link_mails([a, b])
        self.assertEqual((b["reply_to_uid"], b["link_source"]), ("a", "quoted_text"))
        self.assertEqual(b["quotes"], ["a"])
        self.assertEqual(history, [])
        self.assertEqual(stats["segments_matched"], 1)

    def test_forward_links_as_forward(self):
        a = mail("a", LONG_A)
        f = mail("f", "", "2026-10-02T10:00:00", role="forward", quoted=header("A", "01.10.2026 10:00") + LONG_A)
        mp.link_mails([a, f])
        self.assertEqual((f["forward_of_uid"], f["reply_to_uid"]), ("a", ""))

    def test_earlier_mail_not_in_the_archive_is_stored_once(self):
        lost = header("Z", "01.10.2026 09:00", "Ursprung") + LONG_B
        mails = [mail(f"m{i}", f"Antwort {i}.", f"2026-10-0{i + 2}T10:00:00", quoted=lost) for i in range(5)]
        history, stats = mp.link_mails(mails)
        self.assertEqual(len(history), 1, "five quotes of one lost mail give one record")
        rec = history[0]
        self.assertEqual(sorted(rec["seen_in"]), [f"m{i}" for i in range(5)])
        self.assertEqual((rec["from"], rec["day"], rec["subject"]), ("Z", "2026-10-01", "Ursprung"))
        self.assertTrue(rec["id"].startswith("H-"))
        self.assertTrue(all(m["quotes"] == [rec["id"]] for m in mails))

    def test_chain_links_each_level(self):
        a = mail("a", LONG_A, "2026-10-06T10:00:00")
        b = mail("b", LONG_B, "2026-10-06T11:00:00", quoted=header("A", "06.10.2026 10:00") + LONG_A)
        c = mail("c", "Vielen Dank, das reicht uns für die Abstimmung.", "2026-10-06T12:00:00",
                 quoted=header("B", "06.10.2026 11:00") + LONG_B + "\n\n" + header("A", "06.10.2026 10:00") + LONG_A)
        history, _ = mp.link_mails([a, b, c])
        self.assertEqual(c["quotes"], ["b", "a"])
        self.assertEqual(history, [])

    def test_answers_inside_the_quoted_text_are_kept(self):
        a = mail("a", LONG_A + "\n" + LONG_B + "\nWelche Variante bevorzugen Sie für den Anschluss?")
        b = mail("b", "Siehe unten.", "2026-10-02T10:00:00",
                 quoted=header("A", "01.10.2026 10:00") + LONG_A + "\nDas haben wir gestern erledigt\n" + LONG_B
                 + "\nWelche Variante bevorzugen Sie für den Anschluss?")
        _, stats = mp.link_mails([a, b])
        self.assertEqual(b["inline_added"], ["Das haben wir gestern erledigt"])
        self.assertIn("Das haben wir gestern erledigt", b["body_main"])
        self.assertEqual(stats["inline_answers"], 1)

    def test_inline_hint_without_original_is_counted(self):
        b = mail("b", "Antworten siehe unten.", quoted=header("A", "01.10.2026 10:00") + LONG_A)
        _, stats = mp.link_mails([b])
        self.assertEqual(stats["inline_hints"], 1)

    def test_rewrapped_quote_is_no_inline_answer(self):
        a = mail("a", LONG_A)
        wrapped = LONG_A[:60] + "\n" + LONG_A[60:]
        b = mail("b", "Ok.", "2026-10-02T10:00:00", quoted=header("A", "01.10.2026 10:00") + wrapped)
        mp.link_mails([a, b])
        self.assertEqual(b["inline_added"], [])

    def test_same_text_sent_twice(self):
        a, b = mail("a", LONG_A), mail("b", LONG_A, "2026-10-02T10:00:00", thread="U")
        mp.link_mails([a, b])
        self.assertEqual(b["same_text_as"], "a")

    def test_later_mail_is_never_the_original(self):
        b = mail("b", "Ok.", "2026-10-01T10:00:00", quoted=header("A", "02.10.2026 10:00") + LONG_A)
        a = mail("a", LONG_A, "2026-10-02T10:00:00")
        history, _ = mp.link_mails([b, a])
        self.assertEqual(b["reply_to_uid"], "")
        self.assertEqual(len(history), 1)

    def test_signature_does_not_make_two_mails_look_equal(self):
        sig = "\n\nMit freundlichen Grüßen\nFirma Muster GmbH\nMusterstraße 1 in 12345 Musterstadt\nGeschäftsführung Erika Muster und Max Muster\nAmtsgericht Musterstadt"
        others = [mail(f"o{i}", f"Kurz {i}." + sig, f"2026-09-1{i}T10:00:00", thread="O") for i in range(5)]
        a = mail("a", LONG_A + sig)
        b = mail("b", "Ok.", "2026-10-02T10:00:00", quoted=header("A", "01.10.2026 10:00") + LONG_B + sig)
        history, _ = mp.link_mails(others + [a, b])
        self.assertEqual(len(history), 1, "same signature, different text: not the same mail")
        self.assertNotIn("a", b["quotes"])



class Review(unittest.TestCase):
    """Cases from the review of 2026-12-15."""

    def test_attribution_without_quote_marks(self):
        r = mp.parse_body("Yes, agreed.\n\nOn Mon, 12 Jan 2026 at 09:05, Alex Example wrote:\n\nThe slab is 200 mm thick.\nPlease confirm.")
        self.assertEqual((r["own"], r["segments"][0]["text"]), ("Yes, agreed.", "The slab is 200 mm thick.\nPlease confirm."))

    def test_a_list_that_looks_like_a_header(self):
        text = "Please book my trip:\nFrom: Berlin\nTo: Munich\nDate: 12.03.2026\n\nAlso stop the concrete works today."
        self.assertEqual(mp.parse_body(text)["own"], text)

    def test_large_hostile_input_takes_linear_time(self):
        import time
        head = "FYI\n\nFrom: a\nSent: 1.1.2026\nTo: b\nSubject: s\n\n"
        t0 = time.process_time()
        mp.parse_body(head + "log line\n" * 100_000)
        mp.norm_text("<mailto:" * 50_000 + "[cid:" * 50_000 + "[image" * 50_000)
        self.assertEqual(len(mp.parse_body(head * 5_000)["segments"]), mp.MAX_SEGMENTS)
        self.assertLess(time.process_time() - t0, 6)


if __name__ == "__main__":
    unittest.main()
