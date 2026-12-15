import unittest

from mail2miniflux.message import InlineImage, parse_mail
from mail2miniflux.render import (
    build_content,
    build_entry_url,
    embed_inline_images,
    find_web_version_url,
    text_to_html,
)

from .helpers import PNG, make_mail


class EmbedInlineImagesTest(unittest.TestCase):
    def test_replaces_cid_with_data_uri(self):
        images = {"logo": InlineImage("image/png", b"abc")}
        result = embed_inline_images('<img src="cid:logo">', images, 1000)
        self.assertEqual(result, '<img src="data:image/png;base64,YWJj">')

    def test_keeps_cid_when_image_exceeds_limit(self):
        images = {"logo": InlineImage("image/png", b"abc")}
        html = '<img src="cid:logo">'
        self.assertEqual(embed_inline_images(html, images, 2), html)

    def test_keeps_cid_when_image_is_missing(self):
        html = "<img src='cid:other'>"
        self.assertEqual(embed_inline_images(html, {}, 1000), html)


class WebVersionTest(unittest.TestCase):
    def test_finds_view_in_browser_link(self):
        html = '<a href="https://x.example/a">Unsubscribe</a><a href="https://x.example/v?a=1&amp;b=2"><b>View in browser</b></a>'
        self.assertEqual(find_web_version_url(html), "https://x.example/v?a=1&b=2")

    def test_returns_none_without_matching_link(self):
        self.assertIsNone(find_web_version_url('<a href="https://x.example">Home</a>'))

    def test_entry_url_falls_back_to_the_senders_website(self):
        mail = parse_mail(make_mail())
        self.assertEqual(build_entry_url(mail), "https://example.com")

    def test_entry_url_uses_message_id_without_a_known_website(self):
        mail = parse_mail(make_mail(sender="nobody"))
        self.assertEqual(build_entry_url(mail), "mid:issue-1@example.com")


class TextToHtmlTest(unittest.TestCase):
    def test_splits_paragraphs_and_escapes(self):
        self.assertEqual(text_to_html("a < b\nsecond\n\nnext"), "<p>a &lt; b<br>second</p><p>next</p>")

    def test_linkifies_urls_without_trailing_punctuation(self):
        self.assertEqual(
            text_to_html("see https://example.com/a."),
            '<p>see <a href="https://example.com/a">https://example.com/a</a>.</p>',
        )


class BuildContentTest(unittest.TestCase):
    def setUp(self):
        self.mail = parse_mail(make_mail(text="plain text", html="<p>rich</p>"))

    def test_html_mode_prefers_html(self):
        self.assertIn("<p>rich</p>", build_content(self.mail, "html", 1000))

    def test_text_mode_prefers_text(self):
        self.assertEqual(build_content(self.mail, "text", 1000), "<p>plain text</p>")

    def test_falls_back_to_available_body(self):
        mail = parse_mail(make_mail(text=None, html="<p>only</p>"))
        self.assertIn("<p>only</p>", build_content(mail, "text", 1000))

    def test_embeds_images_in_html(self):
        mail = parse_mail(make_mail(html='<img src="cid:logo@example.com">', image=PNG))
        self.assertIn("data:image/png;base64,", build_content(mail, "html", 100000))


if __name__ == "__main__":
    unittest.main()
