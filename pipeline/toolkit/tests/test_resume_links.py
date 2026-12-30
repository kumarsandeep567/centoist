"""Centoist #11: resume_pdf.inline() put markdown link targets into <a href="..."> unchecked, and headless Edge renders
that page from file://. Links are made only for http(s) / mailto targets with no quote, whitespace, angle bracket,
backtick, backslash or star, a bare host or host/path (which gets https://) and tel: phone numbers. Anything else is
plain text plus a stderr warning, and the page carries a CSP that allows the inline style only. Standard library only;
no browser (to_html builds the HTML string, render() is never called).

    ../.venv/Scripts/python.exe -I -X utf8 -m unittest toolkit.tests.test_resume_links -v
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import contextlib
import html.parser
import io
import os
import re
import sys
import unittest

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TOOLKIT, "cli")
for _p in (CLI, TOOLKIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import resume_pdf as rp  # noqa: E402

CSP = ('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
       'style-src \'unsafe-inline\'">')


def inline(s):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        out = rp.inline(s)
    return out, err.getvalue()


class Tags(html.parser.HTMLParser):
    def __init__(self, doc):
        super().__init__()
        self.tags = []
        self.feed(doc)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class HostileLinks(unittest.TestCase):
    def assert_no_link(self, src):
        out, err = inline(src)
        self.assertNotIn("<a ", out, src)
        self.assertNotIn("<script", out.lower(), src)
        self.assertNotIn("<img", out.lower(), src)
        self.assertIn("link target not allowed", err, src)
        return out

    def test_quote_breaks_out_of_attribute(self):
        out = self.assert_no_link('[site](https://example.com/"onmouseover="alert(1))')
        self.assertNotIn('onmouseover="', out)

    def test_single_quote(self):
        self.assert_no_link("[site](https://example.com/'a)")

    def test_script_and_img_after_a_quote(self):
        self.assert_no_link('[site](https://example.com/"><script>alert(1)</script>)')
        self.assert_no_link('[site](https://example.com/"><img/src=//example.org/x>)')

    def test_backslash_escaped_angle_brackets_and_quote(self):
        self.assert_no_link(r"[site](https://example.com/\<script\>)")
        self.assert_no_link('[site](https://example.com/\\"x)')

    def test_other_schemes(self):
        for target in ("javascript:alert(1)", "JavaScript:alert(1)", "file:///C:/Windows/win.ini",
                       "data:text/html,hi", "vbscript:x", "//example.org/x", "http:/x", "https://"):
            self.assert_no_link("[site](%s)" % target)

    def test_bare_host_look_alikes(self):
        for target in ('github.com"onmouseover=', "github.com'onmouseover=", "javascript.com:alert(1)",
                       "//evil.example", "/github.com", "../example.com", "github.com:443", "github.com@evil.example",
                       r"github.com\@evil.example", "github.com?q=1", "github.com#x", "github.com/a%22b",
                       "github.com/<b>", "github.com/**a**", "github.com.", "github..com", "localhost", "127.0.0.1",
                       "git_hub.com/acme",       # "_" is for the path only
                       "C:/x.txt", "a@example.com",
                       "ex\u0430mple.com",        # a Cyrillic letter that looks like "a"
                       "example.co\u017f"):       # long s matches "s" without case
            self.assert_no_link("[site](%s)" % target)

    def test_tel_look_alikes(self):
        for target in ('tel:+1"onmouseover="x', "tel:+1<script>", "tel:+1;ext=2", "tel:alert(1)", "tel:+1,,2",
                       "tel:", "tel:\uff11", "tel://example.org"):
            self.assert_no_link("[call](%s)" % target)

    def test_tel_form_with_spaces_takes_nothing_else(self):
        for src in ('[call](tel:+1 217" onmouseover="x)', "[call](tel:+1 217 javascript:alert(1))",
                    "[call](tel:+1 217 <script>)", "[call](tel:+1\n217)"):
            out, _ = inline(src)
            self.assertNotIn("<a ", out, src)
            self.assertNotIn("<script", out.lower(), src)

    def test_star_cannot_put_a_tag_in_the_href(self):
        self.assert_no_link("[site](https://example.com/**a**)")

    def test_link_text_is_still_shown(self):
        out, _ = inline("[my site](javascript:alert(1))")
        self.assertIn("my site", out)

    def test_markup_in_link_text_stays_text(self):
        out, _ = inline('[<img src=x onerror=alert(1)>](https://example.com)')
        self.assertEqual([t for t, _ in Tags(out).tags if t not in ("a", "span")], [])

    def test_no_injected_tag_or_attribute_anywhere_in_a_page(self):
        evil = ('[a](https://example.com/"autofocus="1) <script>x</script> [b](javascript:alert(1)) '
                '[c](https://example.com/"><iframe//src=//example.org>)')
        md = "\n".join(["# **%s**" % evil, "", evil, "", "# **SKILLS**", "", "## %s\t%s" % (evil, evil),
                        "*%s\t%s*" % (evil, evil), "* %s" % evil, "%s" % evil])
        with contextlib.redirect_stderr(io.StringIO()):
            doc = rp.to_html(md, "10", "friendly")
        body = doc.split("<body>")[1]
        for tag, attrs in Tags(body).tags:
            self.assertIn(tag, ("p", "h2", "div", "span", "ul", "li", "a", "b", "i"))
            self.assertLessEqual(set(attrs), {"class", "href"})
            if tag == "a":
                self.assertRegex(attrs["href"], r"^(?:https?://|mailto:)[^\s\"'<>]+$")


class OrdinaryLinks(unittest.TestCase):
    def assert_html(self, src, want):
        out, err = inline(src)
        self.assertEqual(out, want)
        self.assertEqual(err, "")

    def test_https_and_http(self):
        self.assert_html("[example.com](https://example.com)", '<a href="https://example.com">example.com</a>')
        self.assert_html("[x](http://example.com/a)", '<a href="http://example.com/a">x</a>')

    def test_bare_host_gets_https(self):
        for target in ("github.com/acme", "acme.dev", "www.linkedin.com/in/jordan-sample/",
                       "Example.ORG/a.b/c-d", "github.com/"):
            self.assert_html("[x](%s)" % target, '<a href="https://%s">x</a>' % target)

    def test_underscore_in_a_bare_path(self):
        for src in ("[x](github.com/acme/my_repo)", r"[x](github.com/acme/my\_repo)"):   # Docs escapes the underscore
            self.assert_html(src, '<a href="https://github.com/acme/my_repo">x</a>')

    def test_bare_host_as_its_own_text_keeps_the_no_break_span(self):
        self.assert_html("[jordan-sample.dev](jordan-sample.dev)",
                         '<a href="https://jordan-sample.dev"><span class="nb">jordan-sample.dev</span></a>')

    def test_tel(self):
        for target in ("tel:+12175550123", "tel:+1-217-555-0123", "tel:217.555.0123", "tel:(217)555-0123",
                       "tel:(217) 555-0123", "tel:+1 (217) 555 0123", "TEL:+12175550123"):
            self.assert_html("[call](%s)" % target, '<a href="%s">call</a>' % target)

    def test_text_around_a_tel_link_is_kept(self):
        self.assert_html("[a](tel:+1 217 555 0123) (home) [b](acme.dev) (web)",
                         '<a href="tel:+1 217 555 0123">a</a> (home) <a href="https://acme.dev">b</a> (web)')

    def test_mailto(self):
        self.assert_html("[a@example.com](mailto:a@example.com)",
                         '<a href="mailto:a@example.com">a@example.com</a>')

    def test_ampersand_query_stays_escaped_once(self):
        out, _ = inline("[q](https://example.com/?a=1&b=2)")
        self.assertIn('href="https://example.com/?a=1&amp;b=2"', out)

    def test_hyphens_and_docs_escapes(self):
        out, _ = inline(r"[li](https://www.linkedin.com/in/some\-one\_1/)")
        self.assertIn('href="https://www.linkedin.com/in/some-one_1/"', out)

    def test_apostrophe_in_text_is_unchanged(self):
        self.assert_html("the team's work", "the team's work")


class Csp(unittest.TestCase):
    def test_page_has_csp_before_the_style_and_no_remote_loads(self):
        md = "# **Name**\n\n[x](https://example.com) • a@example.com\n\n# **SKILLS**\n\n* one\n"
        for style in rp.STYLES:
            doc = rp.to_html(md, 10, style)
            self.assertEqual(doc.count(CSP), 1, style)
            self.assertLess(doc.index(CSP), doc.index("<style>"), style)
            self.assertIsNone(re.search(r"url\(|@import|@font-face|<script|<img|<link", doc), style)


if __name__ == "__main__":
    unittest.main()
