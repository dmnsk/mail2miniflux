import unittest

from mail2miniflux.message import parse_mail
from mail2miniflux.routing import route_mail, website_url

from .helpers import make_mail, make_rule, make_settings


class RouteMailTest(unittest.TestCase):
    def test_routes_by_sender_by_default(self):
        route = route_mail(parse_mail(make_mail()), make_settings())
        self.assertEqual((route.key, route.title, route.mode), ("sender:news@example.com", "Example News", "html"))

    def test_rule_overrides_title_and_mode(self):
        rule = make_rule("example", r"@example\.com$", title="Example", mode="text")
        route = route_mail(parse_mail(make_mail()), make_settings(rules=[rule]))
        self.assertEqual((route.key, route.title, route.mode), ("rule:example", "Example", "text"))

    def test_rule_merges_multiple_senders(self):
        settings = make_settings(rules=[make_rule("example", r"@example\.com$")])
        first = route_mail(parse_mail(make_mail(sender="a@example.com")), settings)
        second = route_mail(parse_mail(make_mail(sender="b@example.com")), settings)
        self.assertEqual(first.key, second.key)

    def test_confirmation_subject_goes_to_confirmation_feed(self):
        route = route_mail(parse_mail(make_mail(subject="Please confirm your subscription")), make_settings())
        self.assertEqual(route.key, "confirmations")

    def test_german_confirmation_subject(self):
        route = route_mail(parse_mail(make_mail(subject="Bitte bestätigen Sie Ihre Anmeldung")), make_settings())
        self.assertEqual(route.key, "confirmations")

    def test_disabled_confirmation_pattern(self):
        route = route_mail(parse_mail(make_mail(subject="Please confirm")), make_settings(confirmation=None))
        self.assertEqual(route.key, "sender:news@example.com")

    def test_website_url_drops_mail_subdomains(self):
        self.assertEqual(website_url("a@news.example.com"), "https://example.com")
        self.assertEqual(website_url("a@blog.example.com"), "https://blog.example.com")
        self.assertEqual(website_url("a@mail.de"), "https://mail.de")
        self.assertIsNone(website_url("unknown"))


if __name__ == "__main__":
    unittest.main()
