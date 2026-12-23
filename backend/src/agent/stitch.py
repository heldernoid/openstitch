"""Stitching: says what a control does by writing it on the control, and leaves the rest of the screen alone."""

from __future__ import annotations

import difflib
import html
import re
from collections.abc import Mapping
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from . import page
from .desk import Change, Desk, Screen
from .edits import NotFound

Json = dict[str, Any]

_PRESSED = {"a", "button", "label", "summary", "input"}
_EMPTY = {"input", "img", "br", "hr", "meta", "link", "source", "wbr", "area", "col", "embed", "track"}
_ALLOWED = re.compile(r"data-[a-z][a-z-]*|id|name|required|hidden|aria-(?:pressed|selected|label)")
# A button in a form doesn't add or say anything itself: the form does, once it's filled in.
_ON_FORM = {"data-add", "data-say"}


@dataclass
class Control:
    start: int
    end: int
    words: str
    form: tuple[int, int] | None = None


class _Finder(HTMLParser):
    def __init__(self, code: str) -> None:
        super().__init__(convert_charrefs=True)
        self.lines = [0]
        for line in code.splitlines(keepends=True):
            self.lines.append(self.lines[-1] + len(line))
        self.open: list[tuple[str, Control | None, bool]] = []
        self.forms: list[tuple[int, int]] = []
        self.found: list[Control] = []
        self.feed(code)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, column = self.getpos()
        start = self.lines[line - 1] + column
        end = start + len(self.get_starttag_text() or "")
        told = {k: v or "" for k, v in attrs}
        if tag == "form":
            self.forms.append((start, end))
        control = None
        if tag in _PRESSED or told.get("role") in ("button", "tab", "option"):
            control = Control(start, end, told.get("aria-label") or told.get("placeholder", ""))
            control.form = self.forms[-1] if self.forms else None
            self.found.append(control)
        if tag not in _EMPTY:
            named = bool(told.get("aria-label"))
            self.open.append((tag, None if named else control, "icon" in told.get("class", "").split()))

    def handle_endtag(self, tag: str) -> None:
        if tag == "form" and self.forms:
            self.forms.pop()
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                break

    def handle_data(self, data: str) -> None:
        if any(icon for _, _, icon in self.open):
            return
        for _, control, _ in self.open:
            if control:
                control.words += data


def _plain(words: str) -> str:
    return re.sub(r"\s+", " ", words).strip().lower()


def controls(code: str, press: str) -> list[Control]:
    """Everything with these words on it. Ten buttons that say the same do the same."""
    wanted, found = _plain(press), _Finder(code).found
    exact = [c for c in found if _plain(c.words) == wanted]
    if exact:
        return exact
    near = [c for c in found if wanted and wanted in _plain(c.words)]
    if len({_plain(c.words) for c in near}) == 1:
        return near
    close = difflib.get_close_matches(wanted, [_plain(c.words) for c in found if c.words.strip()], 3, 0.4)
    hint = f" There is: {', '.join(repr(c) for c in dict.fromkeys(close))}." if close else ""
    raise NotFound(f"Nothing to press says {press!r}.{hint}")


def named(attrs: Mapping[str, object]) -> dict[str, str]:
    out = {}
    for key, value in attrs.items():
        name = key.strip().lower().replace("_", "-")
        if not _ALLOWED.fullmatch(name):
            name = f"data-{name}"
        if not _ALLOWED.fullmatch(name):
            raise NotFound(f"{key!r} can't be set here. Only data-… attributes.")
        out[name] = "" if value is True or value is None else str(value)
    return out


def _with(tag: str, attrs: Mapping[str, str]) -> str:
    for name, value in attrs.items():
        tag = re.sub(rf"\s{re.escape(name)}(?:=(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?(?=[\s/>])", "", tag)
        told = f' {name}="{html.escape(value)}"' if value else f" {name}"
        at = len(tag) - (2 if tag.endswith("/>") else 1)
        tag = tag[:at].rstrip() + told + tag[at:]
    return tag


def stitch(code: str, press: str, attrs: Mapping[str, object]) -> str:
    """The same code, in which whatever says `press` now does what `attrs` say."""
    told = named(attrs)
    places: dict[tuple[int, int], dict[str, str]] = {}
    for c in controls(code, press):
        for name, value in told.items():
            place = c.form if c.form and name in _ON_FORM else (c.start, c.end)
            places.setdefault(place, {})[name] = value
    for (start, end), wanted in sorted(places.items(), reverse=True):
        code = code[:start] + _with(code[start:end], wanted) + code[end:]
    return code


async def put_stitch(
    desk: Desk, change: Change, screen: Screen, press: str, attrs: Mapping[str, object], also: str = ""
) -> list[Screen]:
    """Stitches one control, on the shared part when it's in one. Returns the screens that changed."""
    body = page.unfill(page.body_text(screen.code))
    try:
        stitched = stitch(body, press, attrs) if press else body
    except NotFound:
        for name in page.parts_used(screen.code):
            try:
                part = stitch(desk.parts.get(name, ""), press, attrs)
            except NotFound:
                continue
            return await desk.set_part(change, name, part)
        raise
    if also:
        stitched = re.sub(r"</body\s*>\s*\Z", lambda m: also + m.group(0), stitched)
    return [await desk.put(change, screen.name, stitched, ident=screen.id, note="Stitched")]


async def mend(desk: Desk, change: Change, dead: list[Json], boldly: bool = False) -> list[Json]:
    """Stitches what can only mean one thing: a link with a screen's name goes to that screen.

    Boldly, it settles the rest too, for models that can't be asked. Returns what's still dead.
    """
    names = {s.name.lower(): s.name for s in desk.chosen}
    left: list[Json] = []
    done: set[tuple[str, str]] = set()
    for d in dead:
        screen, words = desk.find_exact(d["screen"]), _plain(d["label"])
        near = difflib.get_close_matches(words, names, 1, 0.55 if boldly else 0.85)
        does: Json | None = {"goto": names[near[0]]} if near else {"press": True} if boldly else None
        if words == desk.name.lower():
            does = {"goto": "start"}
        if screen is None or does is None or (screen.name, words) in done:
            if does is None or screen is None:
                left.append(d)
            continue
        try:
            for s in await put_stitch(desk, change, screen, d["label"], does):
                done.add((s.name, words))
        except NotFound:
            left.append(d)
    return left


def adrift(desk: Desk) -> list[str]:
    """Screens nobody can get to."""
    screens = [s for s in desk.chosen if s.ours]
    if len(screens) < 2:
        return []
    leads = {s.name.lower(): {n.lower() for n in page.gotos(s.code)} for s in screens}
    first = desk.first
    reached, todo = {first.name.lower()} if first else set(), [first.name.lower()] if first else []
    while todo:
        for name in leads.get(todo.pop(), set()) - reached:
            reached.add(name)
            todo.append(name)
    return [s.name for s in screens if s.name.lower() not in reached]
