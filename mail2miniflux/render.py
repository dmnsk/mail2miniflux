from __future__ import annotations

import base64
import logging
import re
from html import escape, unescape
from typing import Dict, Optional
from urllib.parse import quote, unquote

from .clean import clean_html
from .message import InlineImage, ParsedMail
from .routing import website_url

logger = logging.getLogger(__name__)

CID_SOURCE = re.compile(r"""(src\s*=\s*["'])cid:([^"']+)(["'])""", re.IGNORECASE)
ANCHOR = re.compile(r"""<a\s[^>]*?href\s*=\s*["'](https?://[^"']+)["'][^>]*>(.*?)</a>""", re.IGNORECASE | re.DOTALL)
WEB_VERSION_LABEL = re.compile(r"browser|web ?version|webansicht|view (it )?online|online ansehen", re.IGNORECASE)
URL = re.compile(r"(https?://[^\s<>\"']+)")
PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
TAG = re.compile(r"<[^>]+>")
TRAILING_PUNCTUATION = ".,;:!?)"


def build_content(mail: ParsedMail, mode: str, max_inline_image_bytes: int) -> str:
    candidates = [("html", mail.html), ("text", mail.text)]
    if mode == "text":
        candidates.reverse()
    for kind, body in candidates:
        if not body:
            continue
        if kind == "html":
            return embed_inline_images(tidy(body), mail.images, max_inline_image_bytes)
        return text_to_html(body)
    return ""


def tidy(html: str) -> str:
    try:
        return clean_html(html)
    except Exception as exc:
        logger.warning("could not tidy the HTML, importing it as it is: %r", exc)
        return html


def build_entry_url(mail: ParsedMail) -> str:
    if mail.html:
        web_version = find_web_version_url(mail.html)
        if web_version:
            return web_version
    return website_url(mail.sender_address) or "mid:" + quote(mail.message_id.strip("<>"), safe="@")


def embed_inline_images(html: str, images: Dict[str, InlineImage], max_bytes: int) -> str:
    def replace(match: "re.Match[str]") -> str:
        image = images.get(unquote(match.group(2)))
        if image is None or len(image.data) > max_bytes:
            return match.group(0)
        encoded = base64.b64encode(image.data).decode("ascii")
        return f"{match.group(1)}data:{image.content_type};base64,{encoded}{match.group(3)}"

    return CID_SOURCE.sub(replace, html)


def find_web_version_url(html: str) -> Optional[str]:
    for match in ANCHOR.finditer(html):
        if WEB_VERSION_LABEL.search(TAG.sub("", match.group(2))):
            return unescape(match.group(1))
    return None


def text_to_html(text: str) -> str:
    paragraphs = (block for block in PARAGRAPH_BREAK.split(text.strip()) if block.strip())
    return "".join(f"<p>{_linkify(block).replace(chr(10), '<br>')}</p>" for block in paragraphs)


def _linkify(block: str) -> str:
    parts = URL.split(block)
    return "".join(_anchor(part) if index % 2 else escape(part) for index, part in enumerate(parts))


def _anchor(url: str) -> str:
    target = url.rstrip(TRAILING_PUNCTUATION)
    tail = url[len(target):]
    return f'<a href="{escape(target)}">{escape(target)}</a>{escape(tail)}'
