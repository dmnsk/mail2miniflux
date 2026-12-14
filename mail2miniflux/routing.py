from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .message import ParsedMail

CONFIRMATION_KEY = "confirmations"


@dataclass(frozen=True)
class Route:
    key: str
    title: str
    mode: str
    named_after_sender: bool = False


def route_mail(mail: ParsedMail, settings: Settings) -> Route:
    if settings.confirmation_pattern and settings.confirmation_pattern.search(mail.subject):
        return Route(CONFIRMATION_KEY, settings.confirmation_feed_title, settings.mode)
    for rule in settings.rules:
        if rule.match_from.search(mail.sender_address):
            return Route(f"rule:{rule.name}", rule.title or mail.sender_name, rule.mode or settings.mode, not rule.title)
    return Route(f"sender:{mail.sender_address}", mail.sender_name, settings.mode, True)
