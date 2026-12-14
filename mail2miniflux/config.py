from __future__ import annotations

import configparser
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Pattern, Tuple

MODES = ("html", "text")
SECURITY_MODES = ("ssl", "starttls")
AFTER_IMPORT_ACTIONS = ("archive", "delete")
RULE_PREFIX = "rule:"
DEFAULT_CONFIRMATION_PATTERN = r"confirm|verif|activate|opt[- ]?in|best[äa]tig|aktivier"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class ImapSettings:
    host: str
    username: str
    password: str
    port: int
    security: str
    mailbox: str
    archive_mailbox: str
    after_import: str


@dataclass(frozen=True)
class MinifluxSettings:
    url: str
    api_key: str
    placeholder_feed_url: str
    category: str
    timeout: int


@dataclass(frozen=True)
class Rule:
    name: str
    match_from: Pattern[str]
    title: Optional[str]
    mode: Optional[str]


@dataclass(frozen=True)
class Settings:
    imap: ImapSettings
    miniflux: MinifluxSettings
    mode: str
    max_inline_image_bytes: int
    confirmation_pattern: Optional[Pattern[str]]
    confirmation_feed_title: str
    rules: Tuple[Rule, ...]


def load_settings(path: Path) -> Settings:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        loaded = parser.read(path, encoding="utf-8")
    except (OSError, configparser.Error) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    if not loaded:
        raise ConfigError(f"cannot read {path}")

    processing = _optional_section(parser, "processing")
    return Settings(
        imap=_imap_settings(_section(parser, "imap")),
        miniflux=_miniflux_settings(_section(parser, "miniflux")),
        mode=_choice(processing, "mode", MODES, "html"),
        max_inline_image_bytes=_integer(processing, "max_inline_image_bytes", 512000),
        confirmation_pattern=_confirmation_pattern(processing),
        confirmation_feed_title=processing.get("confirmation_feed_title", "Newsletter confirmations"),
        rules=tuple(_rules(parser)),
    )


def _section(parser: configparser.ConfigParser, name: str) -> configparser.SectionProxy:
    if not parser.has_section(name):
        raise ConfigError(f"missing section [{name}]")
    return parser[name]


def _optional_section(parser: configparser.ConfigParser, name: str) -> configparser.SectionProxy:
    if not parser.has_section(name):
        parser.add_section(name)
    return parser[name]


def _required(section: configparser.SectionProxy, key: str) -> str:
    value = section.get(key, "").strip()
    if not value:
        raise ConfigError(f"missing option '{key}' in [{section.name}]")
    return value


def _integer(section: configparser.SectionProxy, key: str, default: int) -> int:
    try:
        value = section.getint(key, default)
    except ValueError as exc:
        raise ConfigError(f"option '{key}' in [{section.name}] must be an integer") from exc
    if value <= 0:
        raise ConfigError(f"option '{key}' in [{section.name}] must be positive")
    return value


def _choice(section: configparser.SectionProxy, key: str, allowed: Tuple[str, ...], default: str) -> str:
    value = section.get(key, default).strip().lower()
    if value not in allowed:
        raise ConfigError(f"option '{key}' in [{section.name}] must be one of: {', '.join(allowed)}")
    return value


def _regex(value: str, label: str) -> Pattern[str]:
    try:
        return re.compile(value, re.IGNORECASE)
    except re.error as exc:
        raise ConfigError(f"invalid regular expression for {label}: {exc}") from exc


def _imap_settings(section: configparser.SectionProxy) -> ImapSettings:
    return ImapSettings(
        host=_required(section, "host"),
        username=_required(section, "username"),
        password=_required(section, "password"),
        port=_integer(section, "port", 993),
        security=_choice(section, "security", SECURITY_MODES, "ssl"),
        mailbox=section.get("mailbox", "INBOX").strip(),
        archive_mailbox=section.get("archive_mailbox", "Processed").strip(),
        after_import=_choice(section, "after_import", AFTER_IMPORT_ACTIONS, "archive"),
    )


def _miniflux_settings(section: configparser.SectionProxy) -> MinifluxSettings:
    return MinifluxSettings(
        url=_required(section, "url"),
        api_key=_required(section, "api_key"),
        placeholder_feed_url=_required(section, "placeholder_feed_url"),
        category=section.get("category", "Newsletter").strip(),
        timeout=_integer(section, "timeout", 30),
    )


def _confirmation_pattern(section: configparser.SectionProxy) -> Optional[Pattern[str]]:
    value = section.get("confirmation_pattern", DEFAULT_CONFIRMATION_PATTERN).strip()
    return _regex(value, "confirmation_pattern") if value else None


def _rules(parser: configparser.ConfigParser):
    for section_name in parser.sections():
        if not section_name.startswith(RULE_PREFIX):
            continue
        section = parser[section_name]
        mode = section.get("mode")
        yield Rule(
            name=section_name[len(RULE_PREFIX):],
            match_from=_regex(_required(section, "match_from"), f"[{section_name}] match_from"),
            title=section.get("title"),
            mode=_choice(section, "mode", MODES, "html") if mode else None,
        )
