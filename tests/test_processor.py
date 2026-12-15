import unittest

from mail2miniflux.feeds import FeedRegistry
from mail2miniflux.miniflux import MinifluxError
from mail2miniflux.processor import Processor

from .helpers import make_mail, make_settings


class FakeMailbox:
    def __init__(self, messages):
        self.messages = messages
        self.archived = []

    def uids(self):
        return list(self.messages)

    def fetch(self, uid):
        return self.messages[uid]

    def dispose(self, uid):
        self.archived.append(uid)


class FakeClient:
    def __init__(self, feeds=(), categories=(), fail_import=False):
        self.existing_feeds = list(feeds)
        self.existing_categories = list(categories)
        self.fail_import = fail_import
        self.created_feeds = []
        self.created_categories = []
        self.renamed = []
        self.entries = []
        self.site_urls = []
        self.refreshed = []

    def feeds(self):
        return self.existing_feeds

    def categories(self):
        return self.existing_categories

    def create_category(self, title):
        self.created_categories.append(title)
        return 7

    def create_feed(self, feed_url, category_id):
        self.created_feeds.append((feed_url, category_id))
        return 100 + len(self.created_feeds)

    def rename_feed(self, feed_id, title):
        self.renamed.append((feed_id, title))

    def set_site_url(self, feed_id, site_url):
        self.site_urls.append((feed_id, site_url))

    def refresh_feed(self, feed_id):
        self.refreshed.append(feed_id)

    def import_entry(self, feed_id, entry):
        if self.fail_import:
            raise RuntimeError("boom")
        self.entries.append((feed_id, entry))


def build(messages, client):
    settings = make_settings()
    mailbox = FakeMailbox(messages)
    registry = FeedRegistry(client, settings.miniflux.category, settings.miniflux.placeholder_feed_url)
    return mailbox, Processor(settings, mailbox, client, registry)


class ProcessorTest(unittest.TestCase):
    def test_creates_feed_imports_entry_and_archives(self):
        client = FakeClient()
        mailbox, processor = build({b"1": make_mail()}, client)
        stats = processor.run()

        self.assertEqual((stats.imported, stats.failed), (1, 0))
        self.assertEqual(client.created_categories, ["Newsletter"])
        self.assertEqual(client.created_feeds, [("https://example.org/empty.atom?feed=sender%3Anews%40example.com", 7)])
        self.assertEqual(client.renamed, [(101, "Example News")])
        self.assertEqual(client.site_urls, [(101, "https://example.com")])
        self.assertEqual(client.refreshed, [101])
        (hint_feed_id, hint), (feed_id, entry) = client.entries
        self.assertEqual(hint_feed_id, 101)
        self.assertEqual(hint["external_id"], "mail2miniflux:welcome:101")
        self.assertEqual(hint["published_at"], entry["published_at"] - 1)
        self.assertIn("https://github.com/dmnsk/mail2miniflux", hint["content"])
        self.assertEqual(feed_id, 101)
        self.assertEqual(entry["title"], "Issue 1")
        self.assertEqual(entry["status"], "unread")
        self.assertEqual(entry["external_id"], "<issue-1@example.com>")
        self.assertEqual(mailbox.archived, [b"1"])

    def test_reuses_existing_feed_and_category(self):
        url = "https://example.org/empty.atom?feed=sender%3Anews%40example.com"
        client = FakeClient(feeds=[{"id": 5, "feed_url": url}], categories=[{"id": 3, "title": "Newsletter"}])
        _, processor = build({b"1": make_mail(), b"2": make_mail(message_id="<issue-2@example.com>")}, client)
        processor.run()

        self.assertEqual(client.created_feeds, [])
        self.assertEqual(client.created_categories, [])
        self.assertEqual([feed_id for feed_id, _ in client.entries], [5, 5])

    def test_creates_one_feed_per_sender(self):
        client = FakeClient()
        messages = {b"1": make_mail(), b"2": make_mail(message_id="<2@example.com>")}
        _, processor = build(messages, client)
        processor.run()
        self.assertEqual(len(client.created_feeds), 1)
        self.assertEqual(len(client.entries), 3)

    def test_failed_message_stays_in_mailbox(self):
        client = FakeClient(fail_import=True)
        mailbox, processor = build({b"1": make_mail()}, client)
        with self.assertLogs("mail2miniflux.processor", level="ERROR"):
            stats = processor.run()

        self.assertEqual((stats.imported, stats.failed), (0, 1))
        self.assertEqual(mailbox.archived, [])

    def test_failure_does_not_stop_remaining_messages(self):
        client = FakeClient()
        mailbox, processor = build({b"1": make_mail(), b"2": make_mail(message_id="<2@example.com>")}, client)
        original = client.import_entry
        calls = []

        def flaky(feed_id, entry):
            if entry["external_id"].startswith("mail2miniflux:welcome:"):
                return
            calls.append(entry["title"])
            if len(calls) == 1:
                raise RuntimeError("boom")
            original(feed_id, entry)

        client.import_entry = flaky
        with self.assertLogs("mail2miniflux.processor", level="ERROR"):
            stats = processor.run()

        self.assertEqual((stats.imported, stats.failed), (1, 1))
        self.assertEqual(mailbox.archived, [b"2"])

    def test_disabled_feed_discards_mail_without_importing(self):
        url = "https://example.org/empty.atom?feed=sender%3Anews%40example.com"
        client = FakeClient(feeds=[{"id": 5, "feed_url": url, "disabled": True}])
        mailbox, processor = build({b"1": make_mail()}, client)
        stats = processor.run()

        self.assertEqual((stats.imported, stats.ignored, stats.failed), (0, 1, 0))
        self.assertEqual(client.entries, [])
        self.assertEqual(mailbox.archived, [b"1"])

    def test_category_is_matched_like_miniflux_ignoring_case(self):
        client = FakeClient(categories=[{"id": 3, "title": "newsletter"}])
        _, processor = build({b"1": make_mail()}, client)
        stats = processor.run()

        self.assertEqual((stats.imported, stats.failed), (1, 0))
        self.assertEqual(client.created_categories, [])
        self.assertEqual(client.created_feeds[0][1], 3)

    def test_expected_errors_are_one_line_with_subject_and_sender(self):
        client = FakeClient()

        def reject(feed_id, entry):
            raise MinifluxError("POST /feeds/101/entries/import failed with 400: bad entry")

        client.import_entry = reject
        _, processor = build({b"1": make_mail(subject="Issue 7")}, client)
        with self.assertLogs("mail2miniflux.processor", level="ERROR") as logs:
            stats = processor.run()

        self.assertEqual(stats.failed, 1)
        self.assertEqual(len(logs.records), 1)
        self.assertIsNone(logs.records[0].exc_info)
        self.assertIn('"Issue 7" from news@example.com not imported: POST /feeds/101/entries/import failed', logs.output[0])

    def test_failing_rename_hint_does_not_fail_the_message(self):
        client = FakeClient()
        mailbox, processor = build({b"1": make_mail()}, client)
        original = client.import_entry

        def reject_hint(feed_id, entry):
            if entry["external_id"].startswith("mail2miniflux:welcome:"):
                raise MinifluxError("boom")
            original(feed_id, entry)

        client.import_entry = reject_hint
        with self.assertLogs("mail2miniflux.processor", level="WARNING"):
            stats = processor.run()

        self.assertEqual((stats.imported, stats.failed), (1, 0))
        self.assertEqual(mailbox.archived, [b"1"])

    def test_failing_icon_does_not_fail_the_message(self):
        client = FakeClient()
        mailbox, processor = build({b"1": make_mail()}, client)

        def fail(feed_id):
            raise MinifluxError("boom")

        client.refresh_feed = fail
        with self.assertLogs("mail2miniflux.feeds", level="WARNING"):
            stats = processor.run()

        self.assertEqual((stats.imported, stats.failed), (1, 0))


if __name__ == "__main__":
    unittest.main()
