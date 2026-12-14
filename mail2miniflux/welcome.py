"""The hint imported as the first entry of a feed that is named after its sender."""

from __future__ import annotations

from typing import Any, Dict

PROJECT_URL = "https://github.com/dmnsk/mail2miniflux"
TITLE = "Tipp: Feed umbenennen · Tip: rename this feed"

CONTENT = f"""
<h3>Dieser Feed ist neu</h3>
<p>Er wurde <strong>nach dem Absender</strong> der ersten E-Mail benannt.
Passt der Name nicht? Dann ändere ihn in den <em>Feed-Einstellungen</em>.
Neue Ausgaben landen weiterhin hier.</p>
<hr>
<h3>This feed is new</h3>
<p>It was named <strong>after the sender</strong> of the first email.
Not the name you want? Change it in the <em>feed settings</em>.
New issues will still arrive here.</p>
<hr>
<p><em>powered by <a href="{PROJECT_URL}">mail2miniflux</a></em></p>
""".strip()


def welcome_entry(feed_id: int, published_at: int) -> Dict[str, Any]:
    return {
        "url": PROJECT_URL,
        "title": TITLE,
        "content": CONTENT,
        "author": "mail2miniflux",
        "published_at": published_at,
        "status": "unread",
        "external_id": f"mail2miniflux:welcome:{feed_id}",
    }
