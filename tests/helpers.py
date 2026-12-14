from __future__ import annotations

from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime, timezone
from typing import Optional

from mail2miniflux.config import (
    ImapSettings,
    MinifluxSettings,
    Rule,
    Settings,
    DEFAULT_CONFIRMATION_PATTERN,
)

import re

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xfc\xcf\xc0\xc0\xc0\x00\x00\x04\x85\x01\x80\x84\xa9\x8c!"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make_settings(rules=(), mode: str = "html", confirmation: Optional[str] = DEFAULT_CONFIRMATION_PATTERN) -> Settings:
    return Settings(
        imap=ImapSettings("imap.example.org", "user", "secret", 993, "ssl", "INBOX", "Processed", "archive"),
        miniflux=MinifluxSettings("https://rss.example.org", "token", "https://example.org/empty.atom", "Newsletter", 30),
        mode=mode,
        max_inline_image_bytes=512000,
        confirmation_pattern=re.compile(confirmation, re.IGNORECASE) if confirmation else None,
        confirmation_feed_title="Newsletter confirmations",
        rules=tuple(rules),
    )


def make_rule(name: str, match_from: str, title: Optional[str] = None, mode: Optional[str] = None) -> Rule:
    return Rule(name, re.compile(match_from, re.IGNORECASE), title, mode)


def make_mail(
    sender: str = "Example News <news@example.com>",
    subject: str = "Issue 1",
    text: Optional[str] = "Hello\n\nWorld",
    html: Optional[str] = None,
    image: Optional[bytes] = None,
    message_id: str = "<issue-1@example.com>",
) -> bytes:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "reader@example.org"
    message["Subject"] = subject
    message["Message-ID"] = message_id
    message["Date"] = format_datetime(datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
    if text is not None:
        message.set_content(text)
    if html is not None:
        if text is None:
            message.set_content(html, subtype="html")
        else:
            message.add_alternative(html, subtype="html")
        if image is not None:
            message.get_payload()[-1].add_related(image, "image", "png", cid="<logo@example.com>")
    return message.as_bytes()
