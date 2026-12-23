"""The design system of a project: colours, type and shape as data, not prose."""

from __future__ import annotations

import colorsys
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

_HEX = re.compile(r"^#(?:[0-9a-f]{3}|[0-9a-f]{6})$", re.IGNORECASE)
_FONT = re.compile(r"^[A-Za-z0-9 ]{1,50}$")
_LENGTH = re.compile(r"^\d+(?:\.\d+)?(?:px|rem)$")
_NAME = re.compile(r"^[a-z][a-z0-9-]{0,30}$")

DEFAULT_COLORS: dict[str, str] = {
    "background": "#ffffff",
    "surface": "#f5f5f4",
    "surface-alt": "#e7e5e4",
    "on-background": "#1c1917",
    "on-surface": "#1c1917",
    "muted": "#57534e",
    "border": "#d6d3d1",
    "primary": "#1c1917",
    "primary-hover": "#44403c",
    "on-primary": "#ffffff",
    "accent": "#c2410c",
    "on-accent": "#ffffff",
    "success": "#15803d",
    "warning": "#a16207",
    "error": "#b91c1c",
}

# What has to be readable on what, and how strongly.
_READABLE: list[tuple[str, str, float]] = [
    ("on-background", "background", 4.5),
    ("on-surface", "surface", 4.5),
    ("on-surface", "surface-alt", 4.5),
    ("muted", "background", 4.5),
    ("muted", "surface", 4.5),
    ("on-primary", "primary", 4.5),
    ("on-accent", "accent", 4.5),
]


# What people and models call these.
_CALLED = {
    "bg": "background",
    "paper": "background",
    "base": "background",
    "page": "background",
    "canvas": "background",
    "card": "surface",
    "panel": "surface",
    "surface-1": "surface",
    "surface-2": "surface-alt",
    "tint": "surface-alt",
    "ink": "on-background",
    "text": "on-background",
    "foreground": "on-background",
    "fg": "on-background",
    "brand": "primary",
    "main": "primary",
    "secondary": "accent",
    "highlight": "accent",
    "line": "border",
    "text-muted": "muted",
    "muted-foreground": "muted",
    "subtle": "muted",
    "danger": "error",
    "good": "success",
    "primary-dark": "primary-hover",
    "brand-hover": "primary-hover",
    "on-brand": "on-primary",
}
_MEANT = {
    "case": {"upper": "uppercase", "caps": "uppercase", "normal": "none", "sentence": "none", "title": "none"},
    "buttons": {"round": "pill", "full": "pill", "rounded": "soft", "sharp": "square", "hard": "square"},
    "shadow": {"small": "soft", "medium": "soft", "large": "lifted", "offset": "hard", "flat": "none"},
    "line": {"thin": "thin", "hairline": "thin", "bold": "thick", "medium": "thin", "1px": "thin", "2px": "thick"},
    "space": {"compact": "tight", "roomy": "airy", "loose": "airy", "comfortable": "normal", "dense": "tight"},
    "tracking": {"tighter": "tight", "wider": "wide", "none": "normal"},
}


class Fonts(BaseModel):
    headline: str = "Inter"
    body: str = "Inter"

    @field_validator("headline", "body")
    @classmethod
    def _plain_name(cls, value: str) -> str:
        value = value.strip().strip("'\"")
        if not _FONT.match(value):
            raise ValueError(f"{value!r} is not a font name")
        return value


class Design(BaseModel):
    name: str = "Untitled"
    idea: str = ""
    colors: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_COLORS))
    fonts: Fonts = Field(default_factory=Fonts)
    radius: str = "8px"
    weight: int = Field(default=700, ge=300, le=900)
    tracking: Literal["tight", "normal", "wide"] = "tight"
    case: Literal["none", "uppercase"] = "none"
    buttons: Literal["soft", "pill", "square"] = "soft"
    shadow: Literal["none", "soft", "lifted", "hard"] = "soft"
    line: Literal["none", "thin", "thick"] = "thin"
    space: Literal["tight", "normal", "airy"] = "normal"
    notes: str = ""

    @field_validator("colors")
    @classmethod
    def _known_colors(cls, value: dict[str, str]) -> dict[str, str]:
        colors = dict(DEFAULT_COLORS)
        for name, hex_value in value.items():
            if not _NAME.match(name):
                raise ValueError(f"{name!r} is not a colour name like 'surface-alt'")
            if not _HEX.match(str(hex_value)):
                raise ValueError(f"{name} is {hex_value!r}. Use a hex colour")
            colors[name] = _long_hex(hex_value)
        return colors

    @field_validator("radius")
    @classmethod
    def _length(cls, value: str) -> str:
        value = value.strip()
        if value == "0":
            return "0px"
        if not _LENGTH.match(value):
            raise ValueError(f"radius is {value!r}. Use a length like 8px")
        return value

    def changed(self, patch: dict[str, object]) -> Design:
        """This design with some values replaced. Colours and fonts merge by name."""
        data = self.model_dump()
        for key, value in patch.items():
            if value is None or key not in data:
                continue
            if isinstance(value, dict) and isinstance(data[key], dict):
                data[key] = {**data[key], **value}
            else:
                data[key] = value
        return Design.model_validate(data)


def _long_hex(value: str) -> str:
    value = value.lower()
    if len(value) == 4:
        return "#" + "".join(c * 2 for c in value[1:])
    return value


def _hue(hex_value: str) -> float:
    """0 to 360, or -1 for greys."""
    h, light, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb(hex_value)))
    return h * 360 if s > 0.15 and 0.06 < light < 0.95 else -1.0


def tidy(change: dict[str, Any], base: Design) -> dict[str, Any]:
    """A change the way models write it, made into one that fits. What can't be read is left out."""
    out: dict[str, Any] = {}
    for key, value in change.items():
        key = key.replace("-", "_").lower()
        if key == "colors" and isinstance(value, dict):
            colors: dict[str, str] = {}
            for called, colour in value.items():
                name = str(called).strip().lower().replace("_", "-")
                name = _CALLED.get(name) or name
                if _NAME.match(name) and isinstance(colour, str) and _HEX.match(colour.strip()):
                    colors.setdefault(name, _long_hex(colour.strip()))
            out["colors"] = {**_worked_out(colors, base), **colors}
        elif key == "radius":
            out[key] = f"{value:g}px" if isinstance(value, int | float) else str(value)
        elif key == "weight":
            digits = re.sub(r"\D", "", str(value))
            if digits:
                out[key] = min(900, max(300, int(digits)))
        elif key in _MEANT and isinstance(value, str):
            out[key] = _MEANT[key].get(value.strip().lower(), value.strip().lower())
        elif key == "fonts" and isinstance(value, dict):
            out[key] = {k: v for k, v in value.items() if k in ("headline", "body") and v}
        elif key in ("name", "idea", "notes"):
            out[key] = str(value)
    return out


def _worked_out(given: dict[str, str], base: Design) -> dict[str, str]:
    """A new background or main colour needs new shades to go with it, if they weren't chosen."""
    c = {**base.colors, **given}
    out: dict[str, str] = {}
    if "background" in given or "on-background" in given:
        back, ink = c["background"], c["on-background"]
        dark = _luminance(back) < 0.2
        out["surface"] = (
            _mix(back, "#ffffff", 0.07 if dark else 0.6 if _luminance(back) < 0.93 else 0)
            if (dark or _luminance(back) < 0.93)
            else _mix(back, ink, 0.035)
        )
        out["surface-alt"] = _mix(back, ink, 0.1)
        out["border"] = _mix(back, ink, 0.17)
        out["muted"] = _mix(ink, back, 0.32)
        out["on-surface"] = ink
    if "primary" in given:
        out["primary-hover"] = _mix(c["primary"], c["on-background"], 0.2)
        out["on-primary"] = max(("#ffffff", c["on-background"], "#111111"), key=lambda x: contrast(x, c["primary"]))
    if "accent" in given:
        out["on-accent"] = max(("#ffffff", c["on-background"], "#111111"), key=lambda x: contrast(x, c["accent"]))
    return out


def rgb(hex_value: str) -> tuple[int, int, int]:
    h = _long_hex(hex_value).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _luminance(hex_value: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return float(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)

    r, g, b = (channel(c) for c in rgb(hex_value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _mix(a: str, b: str, share: float) -> str:
    """`share` of b in a."""
    parts = (round(x + (y - x) * share) for x, y in zip(rgb(a), rgb(b), strict=True))
    return "#" + "".join(f"{p:02x}" for p in parts)


def _nudge(front: str, backs: list[tuple[str, float]]) -> str:
    """The nearest colour to `front` that can be read on all of these."""
    ends = sorted(("#000000", "#ffffff"), key=lambda t: -min(contrast(t, b) for b, _ in backs))
    for target in ends:
        for step in range(0, 21):
            tried = _mix(front, target, step / 20)
            if all(contrast(tried, back) >= need for back, need in backs):
                return tried
    return ends[0]


def readable(design: Design) -> tuple[Design, list[str]]:
    """Moves colours just far enough that all text can be read, and says which it moved."""
    colors, moved = dict(design.colors), []
    backs: dict[str, list[tuple[str, float]]] = {}
    for front, back, need in _READABLE:
        backs.setdefault(front, []).append((back, need))
    for front, needs in backs.items():
        better = _nudge(colors[front], [(colors[back], need + 0.05) for back, need in needs])
        if better != colors[front]:
            moved.append(f"{front} went from {colors[front]} to {better} so it can be read")
            colors[front] = better
    return design.model_copy(update={"colors": colors}), moved


def derived(design: Design) -> dict[str, str]:
    """Colours nobody chooses: quiet surfaces and lines for the coloured bands."""
    c = design.colors
    # Away from the words on it, so whatever can be read on the band can be read on its panels.
    brand_soft = _mix(c["primary"], "#000000" if _luminance(c["on-primary"]) > 0.4 else "#ffffff", 0.14)
    ink_soft = _mix(c["on-background"], c["background"], 0.1)
    # Water is blue, even when the brand is red.
    blues = [v for v in (c["primary"], c["accent"]) if 160 <= _hue(v) <= 262]
    return {
        "water": _mix(c["background"], blues[0] if blues else "#3f8fb5", 0.24),
        "brand-soft": brand_soft,
        "brand-line": _mix(c["primary"], c["on-primary"], 0.3),
        "brand-muted": _nudge(_mix(c["on-primary"], c["primary"], 0.22), [(c["primary"], 4.6), (brand_soft, 4.6)]),
        "ink-soft": ink_soft,
        "ink-line": _mix(c["on-background"], c["background"], 0.26),
        "ink-muted": _nudge(
            _mix(c["background"], c["on-background"], 0.28), [(c["on-background"], 4.6), (ink_soft, 4.6)]
        ),
        "ink-primary": _nudge(c["primary"], [(c["on-background"], 4.6), (ink_soft, 4.6)]),
    }


def unreadable(design: Design) -> list[str]:
    """Pairs of colours that nobody could read, before anything is drawn with them."""
    out: list[str] = []
    for front, back, need in _READABLE:
        got = contrast(design.colors[front], design.colors[back])
        if got < need:
            out.append(
                f"{front} {design.colors[front]} on {back} {design.colors[back]} is {got:.1f}:1 and needs {need}:1"
            )
    return out
