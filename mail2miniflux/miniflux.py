from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from . import __version__


class MinifluxError(Exception):
    pass


class MinifluxClient:
    def __init__(self, base_url: str, api_key: str, timeout: int = 30) -> None:
        self._api_root = base_url.rstrip("/") + "/v1"
        self._api_key = api_key
        self._timeout = timeout

    def categories(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/categories")

    def create_category(self, title: str) -> int:
        return self._request("POST", "/categories", {"title": title})["id"]

    def feeds(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/feeds")

    def create_feed(self, feed_url: str, category_id: int) -> int:
        payload = {"feed_url": feed_url, "category_id": category_id}
        return self._request("POST", "/feeds", payload)["feed_id"]

    def rename_feed(self, feed_id: int, title: str) -> None:
        self._request("PUT", f"/feeds/{feed_id}", {"title": title})

    def set_site_url(self, feed_id: int, site_url: str) -> None:
        self._request("PUT", f"/feeds/{feed_id}", {"site_url": site_url})

    def refresh_feed(self, feed_id: int) -> None:
        # A forced refresh also makes Miniflux fetch the icon again.
        self._request("PUT", f"/feeds/{feed_id}/refresh?force=true")

    def import_entry(self, feed_id: int, entry: Dict[str, Any]) -> None:
        self._request("POST", f"/feeds/{feed_id}/entries/import", entry)

    def _request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self._api_root + path,
            data=body,
            method=method,
            headers={
                "X-Auth-Token": self._api_key,
                "Content-Type": "application/json",
                "User-Agent": f"mail2miniflux/{__version__}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            hint = " (check api_key)" if exc.code in (401, 403) else ""
            raise MinifluxError(f"{method} {path} failed with {exc.code}: {_error_message(exc)}{hint}") from exc
        except OSError as exc:
            raise MinifluxError(f"{method} {path} failed: {exc}") from exc
        return json.loads(raw) if raw else None


def _error_message(error: urllib.error.HTTPError) -> str:
    try:
        return json.loads(error.read())["error_message"]
    except (ValueError, KeyError, TypeError):
        return str(error.reason)
