import tempfile
import unittest
from pathlib import Path

from mail2miniflux.config import ConfigError, load_settings

VALID = """
[imap]
host = imap.example.org
username = user
password = p%ss

[miniflux]
url = https://rss.example.org
api_key = token
placeholder_feed_url = https://example.org/empty.atom

[rule:example]
match_from = @example\\.com$
title = Example
mode = text
"""


class LoadSettingsTest(unittest.TestCase):
    def load(self, content: str):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.ini"
            path.write_text(content, encoding="utf-8")
            return load_settings(path)

    def test_loads_valid_config_with_defaults(self):
        settings = self.load(VALID)
        self.assertEqual(settings.imap.port, 993)
        self.assertEqual(settings.imap.password, "p%ss")
        self.assertEqual(settings.imap.after_import, "archive")
        self.assertEqual(settings.mode, "html")
        self.assertEqual(settings.miniflux.category, "newsletter")
        self.assertEqual(settings.miniflux.timeout, 90)
        self.assertEqual(settings.rules[0].name, "example")
        self.assertEqual(settings.rules[0].mode, "text")

    def test_rejects_missing_section(self):
        with self.assertRaisesRegex(ConfigError, r"\[miniflux\]"):
            self.load("[imap]\nhost=a\nusername=b\npassword=c\n")

    def test_rejects_missing_option(self):
        with self.assertRaisesRegex(ConfigError, "api_key"):
            self.load(VALID.replace("api_key = token\n", ""))

    def test_rejects_invalid_mode(self):
        with self.assertRaisesRegex(ConfigError, "mode"):
            self.load(VALID + "\n[processing]\nmode = pdf\n")

    def test_accepts_delete_after_import(self):
        settings = self.load(VALID.replace("password = p%ss", "password = x\nafter_import = delete"))
        self.assertEqual(settings.imap.after_import, "delete")

    def test_rejects_invalid_after_import(self):
        with self.assertRaisesRegex(ConfigError, "after_import"):
            self.load(VALID.replace("password = p%ss", "password = x\nafter_import = trash"))

    def test_rejects_invalid_regex(self):
        with self.assertRaisesRegex(ConfigError, "regular expression"):
            self.load(VALID.replace("@example\\.com$", "(["))

    def test_rejects_non_integer_port(self):
        with self.assertRaisesRegex(ConfigError, "port"):
            self.load(VALID.replace("password = p%ss", "password = x\nport = abc"))

    def test_rejects_unreadable_file(self):
        with self.assertRaises(ConfigError):
            load_settings(Path("/nonexistent/config.ini"))


if __name__ == "__main__":
    unittest.main()
