"""A very small template language for kit blocks.

{{title}}               the value, escaped
{{#items}}…{{/items}}   once per item, or once when it's there and isn't a list
                        ({{n}}, {{first}} and {{last}} say which item it is)
{{^items}}…{{/items}}   when it isn't there
{{.}}                   the item itself, when items are plain words
{{items.length}}        how many there are
{{../title}}            the block's own title, from inside an item
{{amount|1}}            the amount, or 1 when there isn't any
"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence

_TAG = re.compile(r"\{\{\s*([#^/]?)\s*((?:\.\./)?[\w.-]+|\.)(?:\|([^{}]*))?\s*\}\}")


class _Turn(dict[str, object]):
    """Which turn of a loop this is. Unlike an item, it doesn't hide what's outside it."""


def _find(name: str, stack: Sequence[object]) -> object:
    if name == ".":
        return next((s for s in reversed(stack) if not isinstance(s, _Turn)), None)
    if name.startswith("../"):
        name, stack = name[3:], stack[:1]
    first, *rest = name.split(".")
    for scope in reversed(stack):
        if not isinstance(scope, Mapping):
            continue
        if first in scope:
            value: object = scope[first]
            for key in rest:
                if key == "length" and isinstance(value, list):
                    return len(value)
                value = value.get(key) if isinstance(value, Mapping) else None
            return value
        if not isinstance(scope, _Turn):
            # An item without a text shows no text, not the text of what it's in.
            return None
    return None


def _there(value: object) -> bool:
    return value not in (None, False, "", 0) and value != [] and value != {}


def _text(value: object) -> str:
    if value is None or isinstance(value, bool | Mapping):
        return ""
    if isinstance(value, list):
        return html.escape(", ".join(str(v) for v in value))
    return html.escape(str(value))


def render(template: str, slots: Mapping[str, object]) -> str:
    out, end = _render(template, 0, [slots], None)
    if end != len(template):
        raise ValueError("a section is closed that was never opened")
    return out


def _render(template: str, at: int, stack: list[object], inside: str | None) -> tuple[str, int]:
    out: list[str] = []
    while True:
        tag = _TAG.search(template, at)
        if tag is None:
            if inside:
                raise ValueError(f"{{{{#{inside}}}}} is never closed")
            out.append(template[at:])
            return "".join(out), len(template)
        out.append(template[at : tag.start()])
        kind, name, at = tag.group(1), tag.group(2), tag.end()
        if kind == "/":
            if name != inside:
                raise ValueError(f"{{{{/{name}}}}} closes the wrong section")
            return "".join(out), at
        if not kind:
            value = _find(name, stack)
            out.append(_text(value if _there(value) or value == 0 else tag.group(3) or value))
            continue
        value = _find(name, stack)
        start = at
        # Read the section once to find its end, whether or not it shows.
        _, at = _render(template, start, [{}], name)
        if kind == "^":
            if not _there(value):
                out.append(_render(template, start, stack, name)[0])
            continue
        if not _there(value):
            continue
        if not isinstance(value, list):
            out.append(_render(template, start, stack, name)[0])
            continue
        for i, item in enumerate(value, 1):
            turn = _Turn(n=i, first=i == 1, last=i == len(value))
            out.append(_render(template, start, [*stack, item, turn], name)[0])
