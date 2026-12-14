from __future__ import annotations

import argparse
import fcntl
import logging
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, List, Optional

from . import __version__
from .config import ConfigError, Settings, load_settings
from .feeds import FeedRegistry
from .imap import ImapError, ImapMailbox
from .miniflux import MinifluxClient, MinifluxError
from .processor import Processor

logger = logging.getLogger("mail2miniflux")

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_CONFIG = 2

DEFAULT_CONFIG = Path.home() / ".config" / "mail2miniflux" / "config.ini"
DEFAULT_LOCK = Path(tempfile.gettempdir()) / f"mail2miniflux-{os.getuid()}.lock"


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    _configure_logging(args.verbose)

    try:
        settings = load_settings(args.config)
    except ConfigError as exc:
        logger.error("%s", exc)
        return EXIT_CONFIG

    if args.config.stat().st_mode & 0o077:
        logger.warning("config file is accessible by other users: %s", args.config)

    with _exclusive_lock(args.lock_file) as acquired:
        if not acquired:
            logger.warning("another run is in progress")
            return EXIT_OK
        return _run(settings)


def _run(settings: Settings) -> int:
    client = MinifluxClient(settings.miniflux.url, settings.miniflux.api_key, settings.miniflux.timeout)
    registry = FeedRegistry(client, settings.miniflux.category, settings.miniflux.placeholder_feed_url)
    try:
        with ImapMailbox(settings.imap) as mailbox:
            stats = Processor(settings, mailbox, client, registry).run()
    except (ImapError, MinifluxError) as exc:
        logger.error("run aborted: %s", exc)
        return EXIT_FAILURE

    logger.info("imported=%d ignored=%d failed=%d", stats.imported, stats.ignored, stats.failed)
    return EXIT_FAILURE if stats.failed else EXIT_OK


def _parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="mail2miniflux", description="Import newsletters from IMAP into Miniflux.")
    parser.add_argument("-c", "--config", type=Path, default=DEFAULT_CONFIG, help="path to the config file")
    parser.add_argument("--lock-file", type=Path, default=DEFAULT_LOCK, help="path to the lock file")
    parser.add_argument("-v", "--verbose", action="count", default=0, help="increase log verbosity")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def _configure_logging(verbosity: int) -> None:
    level = (logging.WARNING, logging.INFO, logging.DEBUG)[min(verbosity, 2)]
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@contextmanager
def _exclusive_lock(path: Path) -> Iterator[bool]:
    with open(path, "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True
