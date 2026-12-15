import unittest

from mail2miniflux.clean import clean_html
from mail2miniflux.message import parse_mail
from mail2miniflux.render import build_content

from .helpers import make_mail


class LayoutTableTest(unittest.TestCase):
    def test_unwraps_nested_layout_tables(self):
        html = "<table><tr><td><table><tr><td><p>Hello</p></td></tr></table></td></tr></table>"
        self.assertEqual(clean_html(html), "<div><div><p>Hello</p></div></div>")

    def test_keeps_text_of_neighbouring_cells_apart(self):
        result = clean_html("<table><tr><td>one</td><td>two</td></tr></table>")
        self.assertEqual(result, "<div>one</div><div>two</div>")

    def test_keeps_data_tables(self):
        html = "<table><tr><th>Name</th></tr><tr><td>Anna</td></tr></table>"
        self.assertEqual(clean_html(html), "<table><tr><th>Name</th></tr><tr><td>Anna</td></tr></table>")


    def test_header_cells_in_nested_layout_tables_do_not_make_a_data_table(self):
        html = "<table><tr><th><table><tr><td><p>Hi</p></td></tr></table></th></tr></table>"
        self.assertEqual(clean_html(html), "<div><div><p>Hi</p></div></div>")

    def test_drops_empty_cells(self):
        self.assertEqual(clean_html("<table><tr><td></td><td><p>Hi</p></td><td> </td></tr></table>"), "<div><p>Hi</p></div>")


class HiddenAndEmptyTest(unittest.TestCase):
    def test_removes_hidden_preheader(self):
        html = '<div style="display:none;max-height:0">Preview text</div><p>Body</p>'
        self.assertEqual(clean_html(html), "<p>Body</p>")

    def test_removes_other_hiding_tricks(self):
        for style in ("visibility: hidden", "mso-hide:all", "max-height:0px", "opacity:0"):
            self.assertEqual(clean_html(f'<span style="{style}">x</span><p>Body</p>'), "<p>Body</p>", style)

    def test_keeps_content_inside_a_font_size_zero_wrapper(self):
        html = '<table style="font-size:0"><tr><td style="font-size:0px"><p>Body</p></td></tr></table>'
        self.assertEqual(clean_html(html), "<div><p>Body</p></div>")

    def test_keeps_visible_styles_out_but_content_in(self):
        self.assertEqual(clean_html('<p style="color:red;font-size:12px">Hi</p>'), "<p>Hi</p>")

    def test_removes_tracking_pixels_but_keeps_images(self):
        html = '<img src="https://t.example/p.gif" width="1" height="1"><img src="https://x.example/a.png" width="600" alt="A">'
        self.assertEqual(clean_html(html), '<img src="https://x.example/a.png" width="600" alt="A">')

    def test_removes_empty_elements_and_invisible_filler(self):
        html = "<p>&nbsp;</p><p>‌ ‌</p><div> </div><a href='https://x.example'> </a><p>Text</p>"
        self.assertEqual(clean_html(html), "<p>Text</p>")

    def test_collapses_long_runs_of_line_breaks(self):
        self.assertEqual(clean_html("<p>a<br><br><br><br>b</p>"), "<p>a<br><br>b</p>")


ARTICLE = "<p>" + "Interesting sentence number one. " * 20 + "</p>"


class FooterTest(unittest.TestCase):
    def test_sets_the_footer_apart_in_small_type(self):
        footer = '<p>You can <a href="https://x.example/u">unsubscribe</a> at any time.</p>'
        result = clean_html(ARTICLE + footer)
        self.assertEqual(result, ARTICLE + "<hr><small>" + footer + "</small>")

    def test_footer_loses_images_and_links_that_only_held_them(self):
        footer = '<a href="https://x.example"><img src="https://x.example/logo.png" width="200"></a><p>Impressum | <a href="https://x.example/u">Abmelden</a></p>'
        result = clean_html(ARTICLE + footer)
        self.assertIn("<hr><small><p>Impressum | <a href=\"https://x.example/u\">Abmelden</a></p></small>", result)
        self.assertNotIn("logo.png", result)

    def test_images_in_the_body_stay(self):
        result = clean_html('<img src="https://x.example/a.png" width="600">' + ARTICLE + "<p>Unsubscribe</p>")
        self.assertIn("a.png", result)

    def test_marker_in_the_first_half_does_not_start_a_footer(self):
        html = "<p>Our privacy policy changed.</p>" + ARTICLE + ARTICLE
        self.assertNotIn("<small>", clean_html(html))

    def test_short_mails_are_left_alone(self):
        self.assertEqual(clean_html("<p>Please unsubscribe.</p>"), "<p>Please unsubscribe.</p>")

    def test_finds_the_footer_inside_a_wrapper_div(self):
        html = "<table><tr><td>" + ARTICLE + "<p>Datenschutz</p></td></tr></table>"
        self.assertEqual(clean_html(html), "<div>" + ARTICLE + "</div><hr><small><p>Datenschutz</p></small>")

    def test_footer_without_text_after_removing_images_is_ignored(self):
        self.assertNotIn("<small>", clean_html(ARTICLE + '<p><img src="https://x.example/unsubscribe.png" alt="x"></p>'))


class MarkupTest(unittest.TestCase):
    def test_drops_head_styles_scripts_and_comments(self):
        html = "<html><head><title>T</title><style>p{color:red}</style></head><body><!-- c --><script>x()</script><p>Hi</p></body></html>"
        self.assertEqual(clean_html(html), "<p>Hi</p>")

    def test_keeps_links_and_basic_formatting(self):
        html = '<p>Read <a href="https://x.example/?a=1&amp;b=2" class="btn" target="_blank">this</a> <b>now</b> &amp; <i>later</i>.</p>'
        self.assertEqual(clean_html(html), '<p>Read <a href="https://x.example/?a=1&amp;b=2">this</a> <b>now</b> &amp; <i>later</i>.</p>')

    def test_unwraps_fonts_spans_and_centering(self):
        self.assertEqual(clean_html('<center><font size="3"><span class="x">Hi</span></font></center>'), "Hi")

    def test_keeps_cid_images_for_later_embedding(self):
        self.assertEqual(clean_html('<img src="cid:logo@example.com">'), '<img src="cid:logo@example.com">')

    def test_survives_broken_html(self):
        result = clean_html("<div><p>One<p>Two</b></i><td>Three")
        for word in ("One", "Two", "Three"):
            self.assertIn(word, result)

    def test_returns_original_if_nothing_readable_is_left(self):
        html = '<div style="display:none">only hidden</div>'
        self.assertEqual(clean_html(html), html)

    def test_rejects_absurd_nesting(self):
        with self.assertRaises(ValueError):
            clean_html("<div>" * 500)


class BuildContentTest(unittest.TestCase):
    def test_build_content_tidies_html(self):
        mail = parse_mail(make_mail(text=None, html="<table><tr><td><p>Hi</p></td></tr></table>"))
        self.assertEqual(build_content(mail, "html", 1000), "<div><p>Hi</p></div>")

    def test_build_content_falls_back_to_original_html_on_error(self):
        mail = parse_mail(make_mail(text=None, html="<div>" * 500 + "deep"))
        with self.assertLogs("mail2miniflux.render", level="WARNING"):
            result = build_content(mail, "html", 1000)
        self.assertIn("deep", result)


if __name__ == "__main__":
    unittest.main()
