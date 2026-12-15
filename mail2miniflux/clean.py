"""Tidy newsletter HTML before it is handed to Miniflux.

Newsletters are built with nested layout tables, inline styles and hidden pre-header text.
Miniflux strips the styles, which leaves visible table borders and text that was meant to be hidden.
"""

from __future__ import annotations

import re
from html import escape
from html.parser import HTMLParser
from typing import Dict, List, Optional, Union

VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"})
DROP = frozenset({"head", "style", "script", "title", "noscript", "template"})
TABLE_PARTS = frozenset({"table", "thead", "tbody", "tfoot", "tr", "colgroup", "col", "caption"})
CELLS = frozenset({"td", "th"})
UNWRAP = frozenset({"html", "body", "font", "center", "span"})
BLOCKS = frozenset(
    {"p", "div", "ul", "ol", "li", "table", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "pre", "dl", "dt", "dd",
     "figure", "section", "article", "header", "footer", "nav", "aside", "address"}
)
REMOVE_IF_EMPTY = frozenset(
    {"p", "div", "a", "li", "ul", "ol", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "b", "strong", "i", "em", "u"}
)
MEDIA = frozenset({"img", "hr", "video", "audio", "iframe", "svg", "picture"})
ATTRIBUTES: Dict[str, frozenset] = {
    "a": frozenset({"href", "title"}),
    "img": frozenset({"src", "alt", "title", "width", "height"}),
    "ol": frozenset({"start"}),
    "td": frozenset({"colspan", "rowspan"}),
    "th": frozenset({"colspan", "rowspan"}),
}
NO_ATTRIBUTES: frozenset = frozenset()
# font-size:0 is deliberately not listed: newsletters set it on the wrapper around the whole content.
HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|mso-hide\s*:\s*all"
    r"|(?<![\w-])(?:max-height|max-width|opacity)\s*:\s*0(?:\.0+)?(?:px|pt|em|rem|%)?\s*(?:;|!|$)",
    re.IGNORECASE,
)
# The footer starts at the first block in the last part of the text that mentions one of these.
FOOTER_MARKER = re.compile(
    r"abmeld|abbestell|unsubscribe|opt[- ]?out|impressum|imprint|datenschutz|privacy"
    r"|geschäftsführer|handelsregister|\bhrb\b|amtsgericht|©|all rights reserved|alle rechte vorbehalten"
    r"|manage (?:your )?(?:preferences|subscription)|update (?:your )?(?:preferences|profile)"
    r"|no longer (?:wish|want) to receive|nicht mehr erhalten",
    re.IGNORECASE,
)
FOOTER_FROM = 0.5
INLINE = frozenset({"a", "b", "strong", "i", "em", "u", "br", "small", "sub", "sup", "abbr", "cite", "code", "q", "img"})
FOOTER_MIN_TEXT = 300
FOOTER_DROP = frozenset({"img", "picture", "video", "audio", "iframe", "svg", "hr"})
INVISIBLE = re.compile(r"[\s­͏​-‏⁠﻿]+")
MAX_DEPTH = 200


class Node:
    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag: str, attrs: Optional[Dict[str, Optional[str]]] = None, children: Optional[list] = None) -> None:
        self.tag = tag
        self.attrs = attrs or {}
        self.children: List[Union["Node", str]] = children if children is not None else []


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self._stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {name: value for name, value in attrs})
        self._stack[-1].children.append(node)
        if tag not in VOID:
            if len(self._stack) >= MAX_DEPTH:
                raise ValueError("HTML is nested too deeply")
            self._stack.append(node)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index].tag == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        self._stack[-1].children.append(data)


def clean_html(html: str) -> str:
    """Return a tidied copy of the HTML. Returns the input if nothing readable would be left."""
    builder = _Builder()
    builder.feed(html)
    builder.close()
    root = Node("#root", children=_set_footer_apart(_flatten(builder.root.children, data_table=False)))
    if not _has_content(root):
        return html
    return _serialize(root.children).strip()


def _set_footer_apart(children: list) -> list:
    """Put the footer (unsubscribe, imprint, ...) behind a rule, in small type and without images."""
    total = _length(Node("#root", children=children))
    if total < FOOTER_MIN_TEXT:
        return children
    kept, footer = _split_footer(children, 0, total)
    kept, footer = _ungroup(kept), _without_media(_ungroup(footer))
    if not footer or not _has_content(Node("#footer", children=footer)):
        return children
    while kept and (isinstance(kept[-1], str) and not INVISIBLE.sub("", kept[-1]) or isinstance(kept[-1], Node) and kept[-1].tag in ("br", "hr")):
        kept = kept[:-1]
    return kept + [Node("hr"), Node("small", children=footer)]


def _group_runs(children: list) -> list:
    """Wrap lines of running text (separated by single line breaks) into one block each."""
    result: list = []
    run: list = []

    def flush() -> None:
        if len(run) > 1:
            result.append(Node("#run", children=list(run)))
        else:
            result.extend(run)
        run.clear()

    for child in children:
        if isinstance(child, Node) and child.tag not in INLINE:
            flush()
            result.append(child)
            continue
        run.append(child)
        if isinstance(child, Node) and child.tag == "br":
            earlier = [item for item in run[:-1] if not (isinstance(item, str) and not item.strip())]
            if earlier and isinstance(earlier[-1], Node) and earlier[-1].tag == "br":
                flush()
    flush()
    return result


def _ungroup(children: list) -> list:
    result: list = []
    for child in children:
        if isinstance(child, Node):
            child = Node(child.tag, child.attrs, _ungroup(child.children))
            if child.tag == "#run":
                result.extend(child.children)
                continue
        result.append(child)
    return result


def _split_footer(children: list, start: int, total: int, group: bool = True):
    if group:
        children = _group_runs(children)
    position = start
    for index, child in enumerate(children):
        size = _length(child)
        if size and position + size > total * FOOTER_FROM and FOOTER_MARKER.search(_text(child)):
            if isinstance(child, Node) and child.tag in ("div", "#run"):
                inner_kept, inner_footer = _split_footer(child.children, position, total, group=child.tag == "div")
                if inner_footer:
                    kept = children[:index] + ([Node(child.tag, children=inner_kept)] if inner_kept else [])
                    return kept, inner_footer + children[index + 1:]
            if position >= total * FOOTER_FROM:
                while index > 0 and _length(children[index - 1]) == 0:
                    index -= 1  # logos and spacers just above the text belong to the footer
                return children[:index], children[index:]
        position += size
    return children, []


def _without_media(children: list) -> list:
    result: list = []
    for child in children:
        if isinstance(child, str):
            result.append(child)
        elif child.tag not in FOOTER_DROP:
            inner = Node(child.tag, child.attrs, _without_media(child.children))
            if child.tag not in REMOVE_IF_EMPTY and child.tag != "div" or _has_content(inner):
                result.append(inner)
    return result


def _text(node) -> str:
    if isinstance(node, str):
        return node
    return " ".join(_text(child) for child in node.children)


def _length(node) -> int:
    return len(INVISIBLE.sub("", _text(node)))


def _flatten(children: list, data_table: bool) -> list:
    result: list = []
    for child in children:
        result.extend([child] if isinstance(child, str) else _clean(child, data_table))
    return result


def _clean(node: Node, data_table: bool) -> list:
    tag = node.tag
    if tag in DROP or _is_hidden(node):
        return []
    if tag == "table":
        data_table = _is_data_table(node)
    children = _flatten(node.children, data_table)

    if tag == "img":
        return [] if _is_tracking_pixel(node) else [Node("img", _kept_attributes(node))]
    if tag in TABLE_PARTS or tag in CELLS:
        if data_table:
            return _wrap(node, children)
        if tag in CELLS:
            cell = Node("div", children=children)
            return [cell] if _has_content(cell) else []
        return children
    if tag in UNWRAP or ":" in tag:
        return children
    if tag == "div" and not node.attrs and _only_blocks(children):
        return children
    return _wrap(node, children)


def _wrap(node: Node, children: list) -> list:
    wrapped = Node(node.tag, _kept_attributes(node), children)
    if node.tag in REMOVE_IF_EMPTY or node.tag == "div":
        if not _has_content(wrapped):
            return []
    return [wrapped]


def _kept_attributes(node: Node) -> Dict[str, Optional[str]]:
    allowed = ATTRIBUTES.get(node.tag, NO_ATTRIBUTES)
    return {name: value for name, value in node.attrs.items() if name in allowed and value is not None}


def _is_hidden(node: Node) -> bool:
    if "hidden" in node.attrs:
        return True
    return bool(HIDDEN_STYLE.search(node.attrs.get("style") or ""))


def _is_tracking_pixel(node: Node) -> bool:
    sizes = [_pixels(node.attrs.get("width")), _pixels(node.attrs.get("height"))]
    return any(size is not None and size <= 2 for size in sizes)


def _pixels(value: Optional[str]) -> Optional[int]:
    match = re.fullmatch(r"\s*(\d+)\s*(?:px)?\s*", value or "")
    return int(match.group(1)) if match else None


def _is_data_table(node: Node) -> bool:
    """A table with header cells and no tables inside. Layout tables often use th as well."""
    return _contains(node, "th") and not _contains(node, "table")


def _contains(node: Node, tag: str) -> bool:
    return any(isinstance(child, Node) and (child.tag == tag or _contains(child, tag)) for child in node.children)


def _only_blocks(children: list) -> bool:
    for child in children:
        if isinstance(child, str):
            if INVISIBLE.sub("", child):
                return False
        elif child.tag not in BLOCKS:
            return False
    return True


def _has_content(node: Node) -> bool:
    for child in node.children:
        if isinstance(child, str):
            if INVISIBLE.sub("", child):
                return True
        elif child.tag in MEDIA or _has_content(child):
            return True
    return False


def _serialize(children: list) -> str:
    parts: List[str] = []
    breaks = 0
    for child in children:
        if isinstance(child, str):
            if INVISIBLE.sub("", child):
                breaks = 0
            parts.append(escape(child, quote=False))
            continue
        if child.tag == "br":
            breaks += 1
            if breaks <= 2:
                parts.append("<br>")
            continue
        breaks = 0
        attributes = "".join(f' {name}="{escape(value, quote=True)}"' for name, value in child.attrs.items())
        if child.tag in VOID:
            parts.append(f"<{child.tag}{attributes}>")
        else:
            parts.append(f"<{child.tag}{attributes}>{_serialize(child.children)}</{child.tag}>")
    return "".join(parts)
