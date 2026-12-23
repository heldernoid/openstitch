"""The screens as one app that works: one HTML file, with everything it needs inside.

The same file is what people play with, what the agent tests, and what gets exported. For the first
two it may fetch styles and photos. Packed, it needs nothing and nobody.
"""

from __future__ import annotations

import asyncio
import base64
import functools
import html
import io
import re
from collections.abc import Iterable
from typing import Any

import structlog
from PIL import Image, UnidentifiedImageError

from . import page, photos
from .desk import Desk
from .eyes import eyes
from .kit import kit_home
from .web import web

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]

_NOTES = re.compile(r"<!--.*?-->", re.DOTALL)
_BODY = re.compile(r"<body\b([^>]*)>(.*)</body\s*>", re.DOTALL | re.IGNORECASE)
_CLASS = re.compile(r"\bclass=(\"[^\"]*\"|'[^']*')")
_SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script\s*>", re.DOTALL | re.IGNORECASE)
_ICON = re.compile(r"class=\"[^\"]*\b(?:icon|material-symbols-\w+)\b[^\"]*\"[^>]*>\s*([a-z0-9_]+)\s*<")
_TAILWIND = re.compile(
    r"<script\b[^>]*src=\"https://cdn\.tailwindcss\.com[^\"]*\"[^>]*></script>\s*<script[^>]*>\s*tailwind\.config\s*=.*?</script>",
    re.DOTALL,
)
_LINK = re.compile(r"<link\b[^>]*href=\"(https://fonts\.googleapis\.com/[^\"]+)\"[^>]*>")
_SRC = re.compile(r"(<img\b[^>]*?\ssrc=)\"(https://[^\"]+)\"")
_FACE = re.compile(r"@font-face\s*\{(.*?)\}", re.DOTALL)

# What the runtime may write into an icon.
_CHANGING = {"check_circle", "radio_button_unchecked", "pause", "play_arrow", "pause_circle", "play_circle"}


@functools.lru_cache(maxsize=1)
def _runtime() -> tuple[str, str]:
    home = kit_home()
    return (home / "alive.css").read_text(), (home / "alive.js").read_text()


def whole(desk: Desk, first: str = "") -> str:
    """Every screen in one page, which shows them one at a time."""
    screens = [s for s in desk.chosen if s.ours]
    css, js = _runtime()
    templates, classes = [], set[str]()
    for s in screens:
        body = _BODY.search(s.code)
        attrs, inside = (body.group(1), body.group(2)) if body else ("", s.code)
        inside = _NOTES.sub("", inside).strip()
        own = _CLASS.search(attrs)
        classes |= _classes(f"{attrs} {inside}")
        templates.append(
            f'<template data-screen="{html.escape(s.name)}" data-class="{html.escape(own.group(1)[1:-1]) if own else ""}">\n'
            f"{inside}\n</template>"
        )
    head = desk.old_head or page.head_of(desk.design, desk.name)
    start = first or (desk.first.name if desk.first else "")
    # Tailwind only makes styles for classes it can see, and it can't see into templates.
    seen = f'<div hidden id="classes" class="{html.escape(" ".join(sorted(classes)))}"></div>'
    return (
        f'<!DOCTYPE html>\n<html lang="{_language(desk)}">\n'
        + head.replace("</head>", f'<style id="openstitch-app">\n{css}</style>\n</head>')
        + f'\n<body>\n<div id="app" data-app="{desk.id}" data-name="{html.escape(desk.name)}" data-device="{desk.device}"'
        f' data-first="{html.escape(start)}"></div>\n'
        + "\n".join(templates)
        + f"\n{seen}\n<script>\n{js}</script>\n</body>\n</html>\n"
    )


def _classes(code: str) -> set[str]:
    out: set[str] = set()
    for match in _CLASS.finditer(code):
        out |= set(html.unescape(match.group(1)[1:-1]).split())
    for script in _SCRIPT.findall(code):
        out |= {w for w in re.split(r"[\s'\"`<>=;,(){}]+", script) if re.fullmatch(r"-?[a-z][\w:/.\[\]%#-]*", w)}
    return out


def _language(desk: Desk) -> str:
    found = next(
        (m.group(1) for s in desk.chosen if (m := re.search(r"\blang=\"([a-zA-Z-]{2,8})\"", page.body_text(s.code)))),
        "",
    )
    return found or "en"


# ── Packing ───────────────────────────────────────────────────────────────────


async def pack(desk: Desk) -> tuple[str, list[str]]:
    """The app without a single thing to fetch, and what couldn't be put in."""
    code, missing = whole(desk), list[str]()
    css = await eyes.styles(code)
    if css:
        code = _TAILWIND.sub(lambda _: f"<style>{css}</style>", code)
        code = re.sub(r"<div hidden id=\"classes\"[^>]*></div>\n?", "", code)
    else:
        missing.append("the styles, which need a connection the first time")
    code, fonts_missing = await _with_fonts(code)
    code, photos_missing = await _with_photos(code)
    if fonts_missing:
        missing.append("some fonts")
    if photos_missing:
        missing.append(f"{photos_missing} of the photos")
    owed = {c["page"]: c["credit"] for s in desk.chosen for c in photos.credits(s.code)}
    if owed:
        lines = "\n".join(f"  {credit}: {where}" for where, credit in owed.items()).replace("--", "- -")
        code = code.replace("<body>", f"<!--\nPhotos\n{lines}\n-->\n<body>", 1)
    return code, missing


async def _with_fonts(code: str) -> tuple[str, bool]:
    letters = {ord(c) for c in re.sub(r"<(script|style)\b.*?</\1>", "", code, flags=re.DOTALL)}
    icons = sorted(set(_ICON.findall(code)) | _CHANGING)
    missing = False
    for link in _LINK.finditer(code):
        url = html.unescape(link.group(1))
        if "Material+Symbols" in url:
            url = f"{re.sub(r'&display=[a-z]+', '', url)}&icon_names={','.join(icons)}&display=block"
        sheet = await web.get(url)
        css = await _faces(sheet[1].decode(), letters) if sheet else ""
        if css:
            code = code.replace(link.group(0), f"<style>{css}</style>")
        else:
            missing = True
    return code, missing


async def _faces(sheet: str, letters: set[int]) -> str:
    """The parts of a font this app needs. One file often holds every weight."""
    files: dict[str, list[str]] = {}
    for face in _FACE.findall(sheet):
        ranges = re.search(r"unicode-range:\s*([^;]+)", face)
        latin = ranges is not None and "U+0000-00FF" in ranges.group(1)
        if ranges and not latin and not _covers(ranges.group(1), letters - set(range(0x100))):
            continue
        url = re.search(r"url\((https://[^)]+)\)", face)
        if url:
            files.setdefault(url.group(1), []).append(face)
    got = await asyncio.gather(*(web.get(u) for u in files))
    out = []
    for (url_, faces), answer in zip(files.items(), got, strict=True):
        if answer is None:
            return ""
        weights = sorted({int(w) for f in faces for w in re.findall(r"font-weight:\s*(\d+)", f)})
        face = faces[0].replace(url_, f"data:font/woff2;base64,{base64.b64encode(answer[1]).decode()}")
        if len(weights) > 1:
            face = re.sub(r"font-weight:\s*\d+", f"font-weight: {weights[0]} {weights[-1]}", face)
        out.append(f"@font-face {{{face}}}")
    rest = _FACE.sub("", re.sub(r"/\*.*?\*/", "", sheet)).strip()
    return "\n".join([*out, rest])


def _covers(ranges: str, letters: Iterable[int]) -> bool:
    spans = []
    for part in re.findall(r"U\+([0-9A-Fa-f]+)(?:-([0-9A-Fa-f]+))?", ranges):
        low = int(part[0], 16)
        spans.append((low, int(part[1], 16) if part[1] else low))
    return any(a <= n <= b for n in letters for a, b in spans)


async def _with_photos(code: str) -> tuple[str, int]:
    urls = list(dict.fromkeys(html.unescape(u) for _, u in _SRC.findall(code)))

    async def one(url: str) -> str | None:
        answer = await web.get(url)
        if answer is None:
            return None
        return await asyncio.to_thread(_smaller, answer[1])

    got = dict(zip(urls, await asyncio.gather(*(one(u) for u in urls)), strict=True))

    def put(match: re.Match[str]) -> str:
        found = got.get(html.unescape(match.group(2)))
        return f'{match.group(1)}"{found}"' if found else match.group(0)

    return _SRC.sub(put, code), sum(v is None for v in got.values())


def _smaller(data: bytes) -> str | None:
    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return None
    image.thumbnail((1280, 1280))
    out = io.BytesIO()
    image.save(out, "WEBP", quality=74, method=4)
    return f"data:image/webp;base64,{base64.b64encode(out.getvalue()).decode()}"


# ── Trying it ─────────────────────────────────────────────────────────────────


async def check(desk: Desk) -> list[Json] | None:
    """Everything that can be pressed and does nothing: {screen, label, why, html, footer}."""
    if not any(s.ours for s in desk.chosen):
        return []
    return await eyes.press_everything(whole(desk), desk.device)


async def use(desk: Desk, steps: list[Json], start: str = "") -> Json | None:
    """Uses the app like a person: presses, types, and says what happened after each step."""
    return await eyes.use(whole(desk, start), steps, desk.device)


def summary(dead: list[Json]) -> str:
    """The same finding on five screens is one finding."""
    groups: dict[tuple[str, str], list[str]] = {}
    for d in dead:
        groups.setdefault((d["label"], d["why"]), []).append(d["screen"])
    return "\n".join(
        f"- “{label}” {why} (on {', '.join(dict.fromkeys(on))})" for (label, why), on in list(groups.items())[:24]
    )
