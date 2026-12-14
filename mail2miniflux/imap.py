from __future__ import annotations

import imaplib
import logging
import ssl
from types import TracebackType
from typing import List, Optional, Tuple, Type

from .config import ImapSettings

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 60


class ImapError(Exception):
    pass


class ImapMailbox:
    def __init__(self, settings: ImapSettings) -> None:
        self._settings = settings
        self._connection: Optional[imaplib.IMAP4] = None
        self._supports_move = False
        self._needs_expunge = False

    def __enter__(self) -> "ImapMailbox":
        self._connection = self._connect()
        self._supports_move = "MOVE" in self._connection.capabilities
        self._check(self._connection.select(_quote(self._settings.mailbox)), "select mailbox")
        if self._settings.after_import == "archive":
            self._prepare_archive()
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc: Optional[BaseException],
        traceback: Optional[TracebackType],
    ) -> None:
        if self._connection is None:
            return
        try:
            if self._needs_expunge:
                self._connection.expunge()
            self._connection.logout()
        except (imaplib.IMAP4.error, OSError) as error:
            logger.debug("imap shutdown failed: %s", error)

    def uids(self) -> List[bytes]:
        data = self._check(self._require().uid("SEARCH", None, "ALL"), "search")
        return data[0].split()

    def fetch(self, uid: bytes) -> bytes:
        data = self._check(self._require().uid("FETCH", uid, "(BODY.PEEK[])"), "fetch")
        for item in data:
            if isinstance(item, tuple):
                return item[1]
        raise ImapError(f"fetch returned no message body for uid {uid.decode()}")

    def dispose(self, uid: bytes) -> None:
        if self._settings.after_import == "delete":
            self._flag_deleted(uid)
        else:
            self._archive(uid)

    def _connect(self) -> imaplib.IMAP4:
        settings = self._settings
        context = ssl.create_default_context()
        try:
            if settings.security == "ssl":
                connection: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                    settings.host, settings.port, ssl_context=context, timeout=TIMEOUT_SECONDS
                )
            else:
                connection = imaplib.IMAP4(settings.host, settings.port, timeout=TIMEOUT_SECONDS)
                connection.starttls(ssl_context=context)
            connection.login(settings.username, settings.password)
        except (imaplib.IMAP4.error, OSError) as exc:
            raise ImapError(f"cannot connect to {settings.host}:{settings.port}: {exc}") from exc
        return connection

    def _archive(self, uid: bytes) -> None:
        connection = self._require()
        folder = _quote(self._settings.archive_mailbox)
        if self._supports_move:
            self._check(connection.uid("MOVE", uid, folder), "move")
            return
        self._check(connection.uid("COPY", uid, folder), "copy")
        self._flag_deleted(uid)

    def _flag_deleted(self, uid: bytes) -> None:
        self._check(self._require().uid("STORE", uid, "+FLAGS", r"(\Deleted)"), "flag")
        self._needs_expunge = True

    def _prepare_archive(self) -> None:
        folder = _quote(self._settings.archive_mailbox)
        connection = self._require()
        connection.create(folder)
        connection.subscribe(folder)

    def _require(self) -> imaplib.IMAP4:
        if self._connection is None:
            raise ImapError("mailbox is not open")
        return self._connection

    @staticmethod
    def _check(response: Tuple[str, list], action: str) -> list:
        status, data = response
        if status != "OK":
            raise ImapError(f"{action} failed: {data}")
        return data


def _quote(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'
