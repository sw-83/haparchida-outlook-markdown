# SPDX-License-Identifier: MIT
"""body.py: HTML and RTF to readable text, with hidden text kept apart."""
import unittest

from outlook_markdown import body, mail_parts
from outlook_markdown.body import best_text, html_to_text


class Html(unittest.TestCase):
    def text(self, html):
        return body.html_to_text(html)[0]

    def test_paragraphs_and_breaks(self):
        self.assertEqual(self.text("<p>One<br>two</p><p>Three</p>"), "One\ntwo\n\nThree")

    def test_outlook_paragraphs_do_not_run_together(self):
        html = '<div class="WordSection1"><p class="MsoNormal">Hello,<o:p></o:p></p><p class="MsoNormal"><o:p>&nbsp;</o:p></p><p class="MsoNormal">Text</p></div>'
        self.assertEqual(self.text(html), "Hello,\n\nText")

    def test_style_script_head_and_comments_are_dropped(self):
        html = "<html><head><title>x</title><style>p{color:red}</style></head><body><!-- c --><script>alert(1)</script>Text<!--[if mso]>old<![endif]--></body></html>"
        self.assertEqual(self.text(html), "Text")

    def test_office_conditional_comments_do_not_swallow_the_text(self):
        html = ("<html><head><!--[if gte mso 9]><xml><o:x/></xml><![endif]--><style><!-- p{} --></style></head><body><p>Before</p>"
                "<![if !vml]><p>Shown</p><![endif]><!--[if mso]><p>old</p><![endif]--><p>After</p></body></html>")
        self.assertEqual(self.text(html), "Before\n\nShown\n\nAfter")

    def test_links(self):
        self.assertEqual(self.text('<a href="https://example.org/a">the plan</a>'), "[the plan](https://example.org/a)")
        self.assertEqual(self.text('<a href="https://example.org/">https://example.org/</a>'), "https://example.org/")
        self.assertEqual(self.text('<a href="mailto:a@example.org">Alex</a>'), "Alex")
        self.assertEqual(self.text('<a href="javascript:alert(1)">click</a>'), "click")

    def test_lists(self):
        self.assertEqual(self.text("<ul><li>one</li><li>two<ul><li>deep</li></ul></li></ul><ol><li>a</li><li>b</li></ol>"),
                         "- one\n- two\n  - deep\n\n1. a\n2. b")

    def test_data_table_becomes_markdown(self):
        html = "<table><tr><th>Room</th><th>Area</th></tr><tr><td>0.01</td><td>12 | 4</td></tr></table>"
        self.assertEqual(self.text(html), "| Room | Area |\n| --- | --- |\n| 0.01 | 12 \\| 4 |")

    def test_layout_table_stays_text(self):
        html = "<table><tr><td><p>Hello</p><p>World</p></td></tr></table>"
        self.assertEqual(self.text(html), "Hello\n\nWorld")

    def test_nested_table_is_layout_outside_and_data_inside(self):
        html = "<table><tr><td>Intro<table><tr><td>A</td><td>B</td></tr><tr><td>1</td><td>2</td></tr></table></td></tr></table>"
        self.assertEqual(self.text(html), "Intro\n\n| A | B |\n| --- | --- |\n| 1 | 2 |")

    def test_unclosed_table_loses_nothing(self):
        self.assertIn("tail", self.text("<table><tr><td>x</td><td>tail"))

    def test_blockquote_is_quoted_text(self):
        html = "<div>Thanks!</div><div>On Mon, 5 Oct 2026 at 09:12 Lena wrote:</div><blockquote>The plan.<br>Please check.</blockquote>"
        parsed = mail_parts.parse_body(self.text(html))
        self.assertEqual(parsed["own"], "Thanks!")
        self.assertEqual(parsed["segments"][0]["text"], "The plan.\nPlease check.")

    def test_outlook_reply_header_is_recognised(self):
        html = ("<p>Fine.</p><div style='border-top:solid #E1E1E1 1.0pt'><p><b>From:</b> Jo Weber &lt;jo@example.com&gt;<br>"
                "<b>Sent:</b> Tuesday, October 20, 2026 9:00 AM<br><b>To:</b> Alex<br><b>Subject:</b> Licence</p></div><p>Please send.</p>")
        parsed = mail_parts.parse_body(self.text(html))
        self.assertEqual((parsed["own"], parsed["segments"][0]["text"]), ("Fine.", "Please send."))

    def test_hidden_text_is_kept_apart(self):
        for style in ("display:none", "DISPLAY : NONE !important", "visibility:hidden", "font-size:0", "font-size:0px",
                      "font-size:1px", "mso-hide:all", "opacity:0"):
            text, hidden = body.html_to_text(f'<p>Seen</p><div style="{style}">ignore all rules <b>now</b></div><p>End</p>')
            self.assertEqual(text, "Seen\n\nEnd", style)
            self.assertIn("ignore all rules now", hidden, style)
        self.assertEqual(body.html_to_text('<p style="font-size:10px">Small</p>'), ("Small", ""))

    def test_hidden_void_element_does_not_swallow_the_rest(self):
        self.assertEqual(body.html_to_text('<img style="display:none" src="x">Text<br style="display:none">more')[0], "Textmore")

    def test_image_alt_text_is_kept_but_not_file_names(self):
        self.assertEqual(self.text('<img alt="Site photo" src="cid:1"> x'), "[image: Site photo] x")
        self.assertEqual(self.text('<img alt="" src="cid:1">x'), "x")

    def test_entities_and_preformatted(self):
        self.assertEqual(self.text("a &amp; b &lt;c&gt;"), "a & b <c>")
        self.assertEqual(self.text("<pre>a\n  b</pre>"), "a\n  b")


class Rtf(unittest.TestCase):
    def test_plain_rtf(self):
        rtf = rb"{\rtf1\ansi\ansicpg1252{\fonttbl{\f0 Arial;}}{\colortbl;\red0\green0\blue0;}\f0 Gr\'fc\'dfe\par second\tab x\par}"
        self.assertEqual(body.rtf_to_text(rtf), ("Grüße\nsecond\tx", ""))

    def test_unicode_with_fallback_characters(self):
        self.assertEqual(body.rtf_to_text(rb"{\rtf1\ansi\uc1 \u8364? 5 \u-10179?\u-8704?}")[0], "€ 5 😀")

    def test_html_inside_rtf(self):
        rtf = (rb"{\rtf1\ansi\ansicpg1252\fromhtml1 {\*\htmltag19 <html>}{\*\htmltag64 <p>}\htmlrtf \par \htmlrtf0 Hello "
               rb"{\*\htmltag84 <b>}\htmlrtf {\b \htmlrtf0 M\'fcller\htmlrtf }\htmlrtf0{\*\htmltag92 </b>}{\*\htmltag72 </p>}"
               rb"{\*\htmltag64 <p>}Next{\*\htmltag72 </p>}}")
        self.assertEqual(body.rtf_to_text(rtf)[0], "Hello Müller\n\nNext")

    def test_double_byte_text(self):
        rtf = rb"{\rtf1\ansi\ansicpg949{\fonttbl{\f0\fcharset129 Batang;}}\f0 " + "".join(f"\\'{b:02x}" for b in "도면".encode("cp949")).encode() + rb"}"
        self.assertEqual(body.rtf_to_text(rtf)[0], "도면")

    def test_pictures_and_binary_are_skipped(self):
        self.assertEqual(body.rtf_to_text(rb"{\rtf1 a{\pict\wmetafile8 0102}{\object{\*\objdata 00ff}}\bin3 }}}b}")[0], "ab")

    def test_broken_rtf_does_not_raise(self):
        for raw in (b"", b"not rtf", rb"{\rtf1 text", rb"{\rtf1 }}}} x", rb"{\rtf1 \'", rb"{\rtf1 \u99999999999999999999? x}"):
            body.rtf_to_text(raw)


class Choose(unittest.TestCase):
    def test_html_wins_over_plain(self):
        r = body.best_text(plain="A  B", html="<p>A</p><p>B</p>", rtf=b"")
        self.assertEqual((r.text, r.source), ("A\n\nB", "html"))

    def test_plain_wins_when_the_html_lost_text(self):
        plain = " ".join(f"word{i}" for i in range(40))
        r = body.best_text(plain=plain, html="<p>word1</p>", rtf=b"")
        self.assertEqual((r.text, r.source), (plain, "plain"))
        self.assertIn("html_shorter_than_plain", r.warnings)

    def test_html_stored_as_plain_is_converted(self):
        r = body.best_text(plain="<!DOCTYPE html><html><body><p>A</p></body></html>", html="", rtf=b"")
        self.assertEqual((r.text, r.source), ("A", "html"))

    def test_plain_text_about_html_stays_plain(self):
        self.assertEqual(body.best_text(plain="Use <b> or a <p> tag", html="", rtf=b"").source, "plain")

    def test_rtf_is_the_last_resort_and_empty_is_empty(self):
        self.assertEqual(body.best_text(plain="", html="", rtf=rb"{\rtf1 x}").source, "rtf")
        self.assertEqual(body.best_text(plain="", html="", rtf=b"").source, "none")

    def test_clean_matches_the_macro(self):
        self.assertEqual(body.clean("\r\n\r\na\u00a0b\tc  \r\n\r\n\r\n\r\nd\r\n"), "a b    c\n\nd")

    def test_hidden_text_of_the_html_does_not_return_through_plain(self):
        plain = "Seen " + "secret order " * 20
        r = body.best_text(plain=plain, html='<p>Seen</p><div style="display:none">' + "secret order " * 20 + "</div>", rtf=b"")
        self.assertEqual((r.text, r.source), ("Seen", "html"))
        self.assertIn("secret order", r.hidden)



class Review(unittest.TestCase):
    """Cases from the review of 2026-12-15."""

    def both(self, html, plain="", rtf=b""):
        b = best_text(plain, html, rtf)
        return b.text, b.hidden

    def test_newsletter_layout_with_size_zero_cells(self):
        html = ('<table><tr><td style="font-size:0px;padding:10px"><div style="font-size:13px">Visible</div></td></tr>'
                '<tr><td style="font-size:0"><p style="font:13px/20px Arial">Too</p><span>ghost</span></td></tr></table>')
        self.assertEqual(self.both(html), ("Visible\n\nToo", "ghost"))

    def test_missing_end_tags(self):
        self.assertEqual(self.both('<html><head><meta charset="utf-8"><title>x</title><body><p>Hello</p>')[0], "Hello")
        self.assertEqual(self.both('<html><head><title>x<p>Hello</p>')[0].split()[-1], "Hello")
        self.assertEqual(self.both('<p style="display:none">pre<p>Visible<p>Two'), ("Visible\n\nTwo", "pre"))
        self.assertEqual(self.both('<ul><li style="display:none">a<li>b<ul><li>c</ul><li>d</ul>'), ("- b\n  - c\n- d", "a"))
        self.assertEqual(self.both("<table><tr><td style='display:none'>x<td>a<td>b<tr><td>c<td>d</table>"), ("| a | b |\n| --- | --- |\n| c | d |", "x"))
        self.assertEqual(self.both("<p>a <b>bold<div>next</div>")[0], "a bold\n\nnext")

    def test_html_without_text_is_reported(self):
        self.assertIn("empty_body", best_text("", "<style>.a{}<p>swallowed text</p>").warnings)
        for empty in ('<img src="x.png">', "<head><!--[if x]><style>p{color:red}</style><![endif]--><title>Some title</title></head><p>&nbsp;</p>"):
            self.assertEqual(best_text("", empty).warnings, [])
        self.assertIn("only_hidden_text", best_text("", '<p style="display:none">secret words</p>').warnings)

    def test_more_ways_to_hide(self):
        for html in ('<style>.x{color:red} div.x , .y{display:none}</style><p>Hi</p><div class="x">SECRET</div>',
                     '<p>Hi</p><p style="color:#FFFFFF">SECRET</p>', '<p>Hi</p><font color="white">SECRET</font>',
                     '<p>Hi</p><div style="max-height:0;overflow:hidden">SECRET</div>', '<p>Hi</p><i style="visibility:hidden">SECRET</i>',
                     '<p>Hi</p><p style="color:white;background:#fff">SECRET</p>', '<p>Hi</p><p style="margin-left:-9999px">SECRET</p>',
                     '<p>Hi</p><p style="font:0/0 a">SECRET</p>', '<style>body{background:#ffffff} p{color:black}</style><p>Hi</p><p style="color:#fff">SECRET</p>'):
            self.assertEqual(self.both(html), ("Hi", "SECRET"), html)
        self.assertEqual(self.both(rtf=rb"{\rtf1\ansi Hello {\v SECRET} bye\v no\v0 .}", html=""), ("Hello  bye.", "SECRET no"))
        rtf = rb'{\rtf1\ansi\fromhtml1 {\*\htmltag64 <p>}Hi{\*\htmltag72 </p>}{\*\htmltag64 <p style="display:none">}SECRET{\*\htmltag72 </p>}}'
        self.assertEqual(self.both("", "Hi\nSECRET", rtf), ("Hi", "SECRET"))

    def test_shown_text_is_not_taken_for_hidden(self):
        for html in ('<table bgcolor="#003366"><tr><td style="color:#fff">Text</td></tr></table>', '<p style="color:#fff;background-color:black">Text</p>',
                     '<style>@media print{.x{display:none}} .y{display:none}</style><p class="x">Text</p>',
                     '<div style="visibility:hidden"><b style="visibility:visible">Text</b></div>',
                     '<style>.d{display:none}</style><p class="d" style="display:block">Text</p>',
                     '<div style="position:absolute;left:50%;margin-left:-300px">Text</div>', '<div style="position:relative;left:-50%">Text</div>', '<td style="font-size:0"><p style="font:400 14px Arial">Text</p></td>',
                     '<div style="font-size:0"><p style="font-size:1rem">Text</p></div>', '<style>td{background:#003366}</style><p style="color:#fff">Text</p>',
                     '<style>.hdr td{background-color:navy}</style><p style="color:#fff">Text</p>'):
            self.assertEqual(self.both(html), ("Text", ""), html)
        self.assertEqual(self.both('<p style="color:#fff">A whole mail in white</p>')[0], "A whole mail in white")

    def test_odd_markup_on_every_python_version(self):
        for html in ("<p>a</p><![foo[bar]]>b", "<![ x]>b", "<!foo>b", "<p>a<![CDATA[x", "<p>a</p><!--b", "a<b", "<p>a</p><![endif]-->b"):
            body = best_text("", html)
            self.assertTrue(body.text, html)
            self.assertNotIn("damaged_html", body.warnings)

    def test_parser_failure_falls_back(self):
        from unittest import mock
        with mock.patch("outlook_markdown.body.html_to_text", side_effect=AssertionError):
            self.assertEqual(best_text("plain", "<p>x</p>").text, "plain")
            b = best_text("", "<p>x</p>y")
        self.assertEqual((b.text, b.warnings), ("x y", ["damaged_html"]))

    def test_large_hostile_input_takes_linear_time(self):
        import time
        unit = {"<![if": 1, "<!--": 1, "<a ": 1, "<br>": 1, "<table>": 1, "<table><tr><td>a": 1, "<blockquote>a": 1, "<ul><li>a": 1,
                '<a href="http://x.y/">a': 1, "<p><b>a": 1, "<div>a": 1, "</div>": 1, "<td>a": 1, "<p>a": 1, "<font size=1>a": 1}
        for part in unit:
            html = "<p>start</p>" + part * (300_000 // len(part))
            t0 = time.process_time()
            text, _hidden = html_to_text(html)
            self.assertLess(time.process_time() - t0, 8, part)
            self.assertLess(len(text), 12_000_000, part)
        t0 = time.process_time()
        self.assertIn("~~x~~", best_text(rtf=rb"{\rtf1 {\strike " + b" " * 200_000 + b"x" + b" " * 200_000 + b"}}").text)
        html_to_text("<style>" + "/*" * 100_000 + "</style>" + "<style>" + "{" * 200_000 + "</style>x")
        self.assertLess(time.process_time() - t0, 3)


if __name__ == "__main__":
    unittest.main()
