from __future__ import annotations

import logging
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode

from .miniflux import MinifluxClient, MinifluxError

logger = logging.getLogger(__name__)


class FeedRegistry:
    def __init__(self, client: MinifluxClient, category_title: str, placeholder_feed_url: str) -> None:
        self._client = client
        self._category_title = category_title
        self._placeholder_feed_url = placeholder_feed_url
        self._category_id: Optional[int] = None
        self._feed_ids: Optional[Dict[str, int]] = None

    def resolve(self, key: str, title: str, site_url: Optional[str] = None) -> Tuple[int, bool]:
        """Return the feed id and whether the feed was created by this call."""
        feed_url = self._feed_url(key)
        feed_ids = self._known_feeds()
        created = feed_url not in feed_ids
        if created:
            feed_id = self._client.create_feed(feed_url, self._category())
            self._client.rename_feed(feed_id, title)
            feed_ids[feed_url] = feed_id
            logger.info("created feed %r", title)
            if site_url:
                self._set_icon(feed_id, site_url)
        return feed_ids[feed_url], created

    def _set_icon(self, feed_id: int, site_url: str) -> None:
        try:
            self._client.set_site_url(feed_id, site_url)
            self._client.refresh_feed(feed_id)
        except MinifluxError as exc:
            logger.warning("could not set the icon of feed %d: %s", feed_id, exc)

    def _feed_url(self, key: str) -> str:
        separator = "&" if "?" in self._placeholder_feed_url else "?"
        return f"{self._placeholder_feed_url}{separator}{urlencode({'feed': key})}"

    def _known_feeds(self) -> Dict[str, int]:
        if self._feed_ids is None:
            self._feed_ids = {feed["feed_url"]: feed["id"] for feed in self._client.feeds()}
        return self._feed_ids

    def _category(self) -> int:
        if self._category_id is None:
            for category in self._client.categories():
                if category["title"] == self._category_title:
                    self._category_id = category["id"]
                    break
            else:
                self._category_id = self._client.create_category(self._category_title)
        return self._category_id
