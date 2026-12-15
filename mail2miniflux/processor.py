from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Protocol

from .config import Settings
from .feeds import FeedRegistry
from .imap import ImapError
from .message import ParsedMail, parse_mail
from .miniflux import MinifluxClient, MinifluxError
from .render import build_content, build_entry_url
from .routing import Route, route_mail
from .welcome import welcome_entry

logger = logging.getLogger(__name__)


class Mailbox(Protocol):
    def uids(self) -> List[bytes]: ...

    def fetch(self, uid: bytes) -> bytes: ...

    def dispose(self, uid: bytes) -> None: ...


@dataclass
class RunStats:
    imported: int = 0
    ignored: int = 0
    failed: int = 0


class Processor:
    def __init__(
        self, settings: Settings, mailbox: Mailbox, client: MinifluxClient, registry: FeedRegistry
    ) -> None:
        self._settings = settings
        self._mailbox = mailbox
        self._client = client
        self._registry = registry
        self._label = ""

    def run(self) -> RunStats:
        stats = RunStats()
        for uid in self._mailbox.uids():
            self._label = f"message uid={uid.decode()}"
            try:
                imported = self._process(uid)
            except (MinifluxError, ImapError) as exc:
                stats.failed += 1
                logger.error("%s not imported: %s", self._label, exc)
            except Exception as exc:
                stats.failed += 1
                logger.error("%s not imported, unexpected error: %r (use -vv for details)", self._label, exc,
                             exc_info=logger.isEnabledFor(logging.DEBUG))
            else:
                if imported:
                    stats.imported += 1
                else:
                    stats.ignored += 1
        return stats

    def _process(self, uid: bytes) -> bool:
        """Handle one message. Returns False if its feed is disabled and nothing was imported."""
        mail = parse_mail(self._mailbox.fetch(uid))
        self._label = f'"{mail.subject}" from {mail.sender_address}'
        route = route_mail(mail, self._settings)
        feed_id, created = self._registry.resolve(route.key, route.title, route.site_url)
        if self._registry.is_disabled(feed_id):
            self._mailbox.dispose(uid)
            return False
        if created and route.named_after_sender:
            # One second earlier, so that the hint sorts before the first issue.
            self._import_welcome(feed_id, mail.published_at - 1)
        self._client.import_entry(feed_id, self._entry(mail, route))
        self._mailbox.dispose(uid)
        return True

    def _import_welcome(self, feed_id: int, published_at: int) -> None:
        try:
            self._client.import_entry(feed_id, welcome_entry(feed_id, published_at))
        except MinifluxError as exc:
            logger.warning("could not add the rename hint to feed %d: %s", feed_id, exc)

    def _entry(self, mail: ParsedMail, route: Route) -> Dict[str, Any]:
        return {
            "url": build_entry_url(mail),
            "title": mail.subject,
            "content": build_content(mail, route.mode, self._settings.max_inline_image_bytes),
            "author": mail.sender_name,
            "published_at": mail.published_at,
            "status": "unread",
            "external_id": mail.message_id,
        }
