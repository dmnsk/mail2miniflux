from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .config import Settings
from .message import ParsedMail

CONFIRMATION_KEY = "confirmations"
# Subdomains that are only used for sending mail and usually have no website of their own.
MAIL_LABELS = {"e", "em", "email", "info", "m", "mail", "mailer", "news", "newsletter", "newsletters", "post", "send"}
HOSTNAME = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")


@dataclass(frozen=True)
class Route:
    key: str
    title: str
    mode: str
    named_after_sender: bool = False
    site_url: Optional[str] = None


def route_mail(mail: ParsedMail, settings: Settings) -> Route:
    if settings.confirmation_pattern and settings.confirmation_pattern.search(mail.subject):
        return Route(CONFIRMATION_KEY, settings.confirmation_feed_title, settings.mode)
    for rule in settings.rules:
        if rule.match_from.search(mail.sender_address):
            return Route(f"rule:{rule.name}", rule.title or mail.sender_name, rule.mode or settings.mode, not rule.title, website_url(mail.sender_address))
    site_url = website_url(mail.sender_address)
    return Route(f"sender:{mail.sender_address}", mail.sender_name, settings.mode, True, site_url)


def website_url(address: str) -> Optional[str]:
    """Guess the sender's website, which is where Miniflux looks for the feed icon."""
    domain = address.rpartition("@")[2].lower()
    if not HOSTNAME.fullmatch(domain):
        return None
    labels = domain.split(".")
    while len(labels) > 2 and labels[0] in MAIL_LABELS:
        labels = labels[1:]
    return "https://" + ".".join(labels)
