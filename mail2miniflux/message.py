from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from datetime import timezone
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from typing import Dict, Optional


@dataclass(frozen=True)
class InlineImage:
    content_type: str
    data: bytes


@dataclass(frozen=True)
class ParsedMail:
    message_id: str
    sender_address: str
    sender_name: str
    subject: str
    published_at: int
    html: Optional[str]
    text: Optional[str]
    images: Dict[str, InlineImage]


def parse_mail(raw: bytes) -> ParsedMail:
    message = BytesParser(policy=policy.default).parsebytes(raw)
    name, address = parseaddr(str(message.get("From", "")))
    address = address.lower() or "unknown"
    return ParsedMail(
        message_id=_message_id(message, raw),
        sender_address=address,
        sender_name=name or address,
        subject=str(message.get("Subject", "")).strip() or "(no subject)",
        published_at=_timestamp(message),
        html=_body(message, "html"),
        text=_body(message, "plain"),
        images=_inline_images(message),
    )


def _message_id(message: EmailMessage, raw: bytes) -> str:
    value = str(message.get("Message-ID", "")).strip()
    return value or hashlib.sha256(raw).hexdigest()


def _timestamp(message: EmailMessage) -> int:
    try:
        moment = parsedate_to_datetime(str(message["Date"]))
    except (TypeError, ValueError):
        return int(time.time())
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp())


def _body(message: EmailMessage, subtype: str) -> Optional[str]:
    part = message.get_body(preferencelist=(subtype,))
    if part is None:
        return None
    try:
        content = part.get_content()
    except LookupError:
        payload = part.get_payload(decode=True) or b""
        content = payload.decode("utf-8", errors="replace")
    return content.strip() or None


def _inline_images(message: EmailMessage) -> Dict[str, InlineImage]:
    images: Dict[str, InlineImage] = {}
    for part in message.walk():
        content_id = part.get("Content-ID")
        if not content_id or part.get_content_maintype() != "image":
            continue
        payload = part.get_payload(decode=True)
        if payload:
            images[str(content_id).strip().strip("<>")] = InlineImage(part.get_content_type(), payload)
    return images
