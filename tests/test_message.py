import unittest

from mail2miniflux.message import parse_mail

from .helpers import PNG, make_mail


class ParseMailTest(unittest.TestCase):
    def test_extracts_headers(self):
        mail = parse_mail(make_mail())
        self.assertEqual(mail.sender_address, "news@example.com")
        self.assertEqual(mail.sender_name, "Example News")
        self.assertEqual(mail.subject, "Issue 1")
        self.assertEqual(mail.message_id, "<issue-1@example.com>")
        self.assertEqual(mail.published_at, 1767323045)

    def test_decodes_encoded_headers(self):
        mail = parse_mail(make_mail(sender="=?utf-8?q?M=C3=BCller?= <m@example.com>", subject="Grüße"))
        self.assertEqual(mail.sender_name, "Müller")
        self.assertEqual(mail.subject, "Grüße")

    def test_reads_html_and_text_parts(self):
        mail = parse_mail(make_mail(text="plain", html="<p>rich</p>"))
        self.assertEqual(mail.text, "plain")
        self.assertIn("<p>rich</p>", mail.html)

    def test_collects_inline_images(self):
        html = '<img src="cid:logo@example.com">'
        mail = parse_mail(make_mail(html=html, image=PNG))
        self.assertEqual(mail.images["logo@example.com"].data, PNG)
        self.assertEqual(mail.images["logo@example.com"].content_type, "image/png")

    def test_falls_back_to_hash_without_message_id(self):
        raw = make_mail().replace(b"Message-ID: <issue-1@example.com>\n", b"")
        self.assertEqual(len(parse_mail(raw).message_id), 64)

    def test_handles_missing_sender_and_subject(self):
        mail = parse_mail(b"Content-Type: text/plain\n\nbody\n")
        self.assertEqual(mail.sender_address, "unknown")
        self.assertEqual(mail.subject, "(no subject)")


if __name__ == "__main__":
    unittest.main()
