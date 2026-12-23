"""Things drawn by code, because models draw them badly: charts, maps, faces, places, cloth.

Everything takes its colours from the design, so it changes with it.
"""

from __future__ import annotations

import html
import math
import random
import re
import zlib
from collections.abc import Callable, Mapping

Attrs = Mapping[str, str]


def _c(name: str, alpha: float | None = None) -> str:
    return f"rgb(var(--c-{name}))" if alpha is None else f"rgb(var(--c-{name}) / {alpha})"


def _seed(*words: str) -> random.Random:
    return random.Random("|".join(words))


def _numbers(raw: str) -> list[float]:
    return [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", raw.replace(" ", ","))]


def _words(raw: str) -> list[str]:
    return [w.strip() for w in raw.split(",") if w.strip()] if raw else []


def _short(n: float) -> str:
    for size, mark in ((1e6, "M"), (1e3, "k")):
        if abs(n) >= size * (10 if mark == "k" else 1):
            return f"{n / size:.1f}".rstrip("0").rstrip(".") + mark
    return f"{n:,.0f}" if n == int(n) or abs(n) >= 100 else f"{n:g}"


def _size(attrs: Attrs, name: str, default: int, most: int = 900) -> int:
    found = _numbers(attrs.get(name, ""))
    return int(min(max(found[0], 12), most)) if found else default


# ── Charts ────────────────────────────────────────────────────────────────────

_SERIES = ["primary", "accent", "success", "warning", "muted", "error"]


def _ticks(low: float, top: float) -> list[float]:
    """Round numbers up the side, from just under the lowest to just over the highest."""
    raw = ((top - low) or 1) / 4
    ten = 10 ** math.floor(math.log10(raw))
    step = next(ten * m for m in (1, 2, 5, 10) if ten * m >= raw * 0.95)
    first, last = math.floor(low / step), math.ceil(top / step - 1e-9)
    return [k * step for k in range(first, max(last, first + 1) + 1)]


def _legend(names: list[str]) -> str:
    if not names:
        return ""
    items = "".join(
        f'<span class="inline-flex items-center gap-1.5"><i class="h-2 w-2 rounded-full" '
        f'style="background:{_c(_SERIES[i % 6])}"></i>{html.escape(n)}</span>'
        for i, n in enumerate(names)
    )
    return f'<div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">{items}</div>'


def _path(points: list[tuple[float, float]]) -> str:
    out = f"M{points[0][0]:.2f} {points[0][1]:.2f}"
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        mid = (x0 + x1) / 2
        out += f"C{mid:.2f} {y0:.2f} {mid:.2f} {y1:.2f} {x1:.2f} {y1:.2f}"
    return out


def _axis(labels: list[str], pad: str = "pl-10") -> str:
    if not labels:
        return ""
    # Past eight or so they'd run into each other on a phone.
    every = max(1, math.ceil(len(labels) / 8))
    cells = "".join(
        f'<span class="min-w-0 flex-1 truncate text-center">{html.escape(w) if i % every == 0 else ""}</span>'
        for i, w in enumerate(labels)
    )
    return f'<div class="mt-2 flex {pad} text-[11px] text-muted">{cells}</div>'


def _lines(attrs: Attrs, filled: bool) -> str:
    series = [_numbers(attrs.get("values", "")), _numbers(attrs.get("also", ""))]
    series = [s if len(s) > 1 else s * 2 for s in series if s]
    if not series:
        return _nothing("chart needs values")
    height, unit = _size(attrs, "height", 200), attrs.get("unit", "")
    ticks = _ticks(min(0.0, *(min(s) for s in series)), max(max(s) for s in series))
    low, top = ticks[0], ticks[-1]
    marks = "".join(
        f'<div class="relative border-t border-border/70"><span class="absolute -top-2 left-0 '
        f'-translate-x-full pr-2 text-[11px] leading-4 text-muted">'
        f"{html.escape(_short(tick))}{html.escape(unit) if unit == '%' else ''}"
        f"</span></div>"
        for tick in reversed(ticks)
    )
    shapes, ident = "", f"g{zlib.crc32(repr(sorted(attrs.items())).encode()) % 99999}"
    for i, values in reversed(list(enumerate(series))):
        points = [(100 * k / (len(values) - 1), 100 - 100 * (v - low) / (top - low)) for k, v in enumerate(values)]
        line, colour = _path(points), _c(_SERIES[i])
        if filled and i == 0:
            shapes += (
                f'<linearGradient id="{ident}" x1="0" y1="0" x2="0" y2="1">'
                f'<stop offset="0" stop-color="{colour}" stop-opacity=".28"/>'
                f'<stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient>'
                f'<path d="{line}L100 100L0 100Z" fill="url(#{ident})"/>'
            )
        dash = ' stroke-dasharray="4 4"' if i else ""
        shapes += (
            f'<path d="{line}" fill="none" stroke="{colour}" stroke-width="2.5"{dash} '
            f'stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
        )
    last = 100 - 100 * (series[0][-1] - low) / (top - low)
    dot = (
        f'<i class="absolute right-0 h-3 w-3 -translate-y-1/2 translate-x-1/2 rounded-full border-2 '
        f'border-background" style="top:{last:.1f}%;background:{_c("primary")}"></i>'
    )
    return (
        f'<div role="img" aria-label="{html.escape(attrs.get("label", "Chart"))}" class="w-full">'
        f'<div class="relative ml-10 mt-2" style="height:{height}px">'
        f'<div class="absolute inset-0 flex flex-col justify-between">{marks}</div>'
        f'<svg class="absolute inset-0 h-full w-full overflow-visible" viewBox="0 0 100 100" '
        f'preserveAspectRatio="none" aria-hidden="true">{shapes}</svg>{dot}</div>'
        f"{_axis(_words(attrs.get('labels', '')))}{_legend(_words(attrs.get('names', '')))}</div>"
    )


def _spark(attrs: Attrs) -> str:
    values = _numbers(attrs.get("values", ""))
    if len(values) < 2:
        return _nothing("spark needs values")
    low, high = min(values), max(values)
    span = (high - low) or 1
    points = [(100 * k / (len(values) - 1), 92 - 84 * (v - low) / span) for k, v in enumerate(values)]
    colour = _c(attrs.get("tone", "primary") if attrs.get("tone") in _SERIES else "primary")
    line = _path(points)
    return (
        f'<svg class="block w-full" style="height:{_size(attrs, "height", 40)}px" viewBox="0 0 100 100" '
        f'preserveAspectRatio="none" aria-hidden="true"><path d="{line}L100 100L0 100Z" fill="{colour}" '
        f'fill-opacity=".12"/><path d="{line}" fill="none" stroke="{colour}" stroke-width="2" '
        f'vector-effect="non-scaling-stroke"/></svg>'
    )


def _bars(attrs: Attrs) -> str:
    values, also = _numbers(attrs.get("values", "")), _numbers(attrs.get("also", ""))
    if not values:
        return _nothing("chart needs values")
    top = max(max(values), *(also or [0])) or 1
    strong = _numbers(attrs.get("strong", ""))
    chosen = int(strong[0]) - 1 if strong else -1
    unit = attrs.get("unit", "")
    cells = ""
    for i, v in enumerate(values):
        faded = chosen >= 0 and i != chosen
        fill = _c("primary", 0.25) if faded else _c("primary")
        second = (
            f'<div class="w-full max-w-6 rounded-t" style="height:{100 * also[i] / top:.1f}%;'
            f'background:{_c("accent")}"></div>'
            if i < len(also)
            else ""
        )
        shows = len(values) <= 12 and not also
        told = (
            f'<span class="absolute -top-5 left-1/2 -translate-x-1/2 whitespace-nowrap text-[11px] '
            f'font-medium text-on-surface">{html.escape(_short(v))}{html.escape(unit) if unit == "%" else ""}</span>'
            if shows
            else ""
        )
        cells += (
            f'<div class="flex h-full min-w-0 flex-1 items-end justify-center gap-0.5">'
            f'<div class="relative w-full max-w-10 rounded-t" style="height:{max(1, 100 * v / top):.1f}%;'
            f'background:{fill}">{told}</div>{second}</div>'
        )
    return (
        f'<div role="img" aria-label="{html.escape(attrs.get("label", "Chart"))}" class="w-full">'
        f'<div class="flex items-end gap-1.5 border-b border-border pt-6 sm:gap-2.5" '
        f'style="height:{_size(attrs, "height", 200)}px">{cells}</div>'
        f"{_axis(_words(attrs.get('labels', '')), '')}{_legend(_words(attrs.get('names', '')))}</div>"
    )


def _rows(attrs: Attrs) -> str:
    values, labels = _numbers(attrs.get("values", "")), _words(attrs.get("labels", ""))
    if not values:
        return _nothing("chart needs values")
    top, unit = max(values) or 1, attrs.get("unit", "")
    rows = "".join(
        f'<div><div class="mb-1 flex justify-between gap-3 text-sm"><span class="min-w-0 truncate">'
        f'{html.escape(labels[i] if i < len(labels) else "")}</span><span class="font-medium tabular-nums">'
        f"{html.escape(_short(v))}{html.escape(unit)}</span></div>"
        f'<div class="h-2 overflow-hidden rounded-full bg-border/60"><div class="h-full rounded-full" '
        f'style="width:{100 * v / (100 if unit == "%" else top):.1f}%;background:{_c("primary")}"></div></div></div>'
        for i, v in enumerate(values)
    )
    return f'<div class="w-full space-y-4">{rows}</div>'


def _donut(attrs: Attrs) -> str:
    values, labels = _numbers(attrs.get("values", "")), _words(attrs.get("labels", ""))
    total = sum(values)
    if not total:
        return _nothing("chart needs values")
    ring, at = "", 0.0
    for i, v in enumerate(values[:6]):
        share = 100 * v / total
        ring += (
            f'<circle r="15.9155" cx="21" cy="21" fill="none" stroke="{_c(_SERIES[i])}" stroke-width="5.5" '
            f'stroke-dasharray="{max(share - 0.8, 0.2):.2f} {100 - max(share - 0.8, 0.2):.2f}" '
            f'stroke-dashoffset="{25 - at:.2f}"/>'
        )
        at += share
    keys = "".join(
        f'<li class="flex items-center gap-2 text-sm"><i class="h-2.5 w-2.5 shrink-0 rounded-full" '
        f'style="background:{_c(_SERIES[i])}"></i><span class="min-w-0 flex-1 truncate">{html.escape(w)}</span>'
        f'<span class="font-medium tabular-nums">{100 * values[i] / total:.0f}%</span></li>'
        for i, w in enumerate(labels[: min(6, len(values))])
    )
    middle = html.escape(attrs.get("middle", ""))
    size = _size(attrs, "height", 168)
    return (
        f'<div class="flex w-full flex-wrap items-center gap-6"><div class="relative shrink-0" '
        f'style="width:{size}px;height:{size}px"><svg viewBox="0 0 42 42" class="h-full w-full" role="img" '
        f'aria-label="{html.escape(attrs.get("label", "Chart"))}">{ring}</svg>'
        f'<strong class="absolute inset-0 grid place-items-center text-center font-headline text-xl">{middle}'
        f'</strong></div><ul class="min-w-[9rem] flex-1 space-y-2">{keys}</ul></div>'
    )


def _ring(attrs: Attrs) -> str:
    found = _numbers(attrs.get("values", attrs.get("value", "")))
    value = min(max(found[0] if found else 0, 0), 100)
    size, middle = _size(attrs, "height", 96), attrs.get("middle") or f"{value:g}%"
    letters = min(size / 5, size * 1.05 / max(len(middle), 1))  # it has to fit inside the ring
    return (
        f'<div class="relative shrink-0" style="width:{size}px;height:{size}px"><svg viewBox="0 0 36 36" '
        f'class="h-full w-full -rotate-90" aria-hidden="true"><circle r="15.9155" cx="18" cy="18" fill="none" '
        f'stroke="{_c("border")}" stroke-width="3.4"/><circle r="15.9155" cx="18" cy="18" fill="none" '
        f'stroke="{_c("primary")}" stroke-width="3.4" stroke-linecap="round" stroke-dasharray="{value} 100"/></svg>'
        f'<strong class="absolute inset-0 grid place-items-center font-headline" style="font-size:{letters:.0f}px">'
        f"{html.escape(middle)}</strong></div>"
    )


def _split(attrs: Attrs) -> str:
    values, labels = _numbers(attrs.get("values", ""))[:6], _words(attrs.get("labels", ""))
    total = sum(values) or 1
    bar = "".join(
        f'<div style="width:{100 * v / total:.1f}%;background:{_c(_SERIES[i])}"></div>' for i, v in enumerate(values)
    )
    return (
        f'<div class="w-full"><div class="flex h-3 gap-0.5 overflow-hidden rounded-full">{bar}</div>'
        f"{_legend(labels[:6])}</div>"
    )


def _heat(attrs: Attrs) -> str:
    values = _numbers(attrs.get("values", ""))
    if len(values) < 14:
        rng = _seed("heat", attrs.get("label", ""), attrs.get("values", ""))
        values = [rng.choice([0, 0, 1, 2, 3, 4]) for _ in range(7 * 20)]
    top = max(values) or 1
    cells = "".join(
        f'<i class="aspect-square rounded-[3px]" style="background:'
        f'{_c("primary", round(0.2 + 0.8 * v / top, 2)) if v else _c("border", 0.6)}"></i>'
        for v in values
    )
    return (
        f'<div role="img" aria-label="{html.escape(attrs.get("label", "Activity"))}" class="grid w-full '
        f'grid-flow-col gap-1" style="grid-template-rows:repeat(7,minmax(0,1fr))">{cells}</div>'
    )


def chart(attrs: Attrs) -> str:
    kinds: dict[str, Callable[[Attrs], str]] = {
        "line": lambda a: _lines(a, False),
        "area": lambda a: _lines(a, True),
        "bar": _bars,
        "rows": _rows,
        "donut": _donut,
        "ring": _ring,
        "spark": _spark,
        "split": _split,
        "heat": _heat,
    }
    return kinds.get(attrs.get("type", "area"), kinds["area"])(attrs)


def _nothing(why: str) -> str:
    return f'<div class="rounded border border-dashed border-border p-4 text-sm text-muted">{html.escape(why)}</div>'


# ── Faces ─────────────────────────────────────────────────────────────────────

_SKIN = [
    ("#f6d3bd", "#e8b699"),
    ("#e8b48f", "#d29a72"),
    ("#c98a5e", "#b07247"),
    ("#a0663f", "#87522f"),
    ("#7a4a2d", "#623820"),
    ("#573320", "#432515"),
]
_HAIR = ["#1d1715", "#2e1f19", "#4a2f20", "#7a4b27", "#b07a3c", "#8b8784", "#c9c5bf", "#6d2b1d"]
_HAIRS = [
    # short, side part, bob, long, curls, bun, buzz, headwrap
    ("", "M26 44C24 22 42 14 54 16C70 17 77 30 74 45C70 36 62 32 48 33C38 34 30 37 26 44Z"),
    ("", "M27 46C23 26 36 14 52 15C68 16 76 28 73 45C71 38 69 34 66 32C56 36 42 36 34 29C30 33 28 39 27 46Z"),
    (
        "M24 62C18 30 32 12 50 12C70 12 82 30 76 62L66 64L64 40L36 40L34 64Z",
        "M28 44C26 26 38 17 50 17C64 17 74 27 72 44C64 40 58 34 54 27C48 36 38 42 28 44Z",
    ),
    (
        "M22 84C16 40 26 10 50 10C76 10 84 42 78 84L64 82L66 40L34 40L36 82Z",
        "M28 46C27 26 38 16 50 16C64 16 73 27 72 46C67 40 60 34 50 24C44 34 36 41 28 46Z",
    ),
    (
        "M20 46C14 36 20 26 28 24C30 12 44 8 52 11C62 6 74 14 74 24C84 28 86 40 79 48C80 56 74 58 71 54L29 54C24 58 18 54 20 46Z",
        "M28 42C27 28 36 20 42 24C46 17 56 18 58 24C66 21 73 30 72 42C66 35 58 34 50 35C42 34 34 36 28 42Z",
    ),
    (
        "M41 12a10 10 0 1 1 18 0a10 10 0 1 1-18 0Z",
        "M27 44C25 25 38 16 50 16C63 16 75 25 73 44C69 32 60 27 50 27C40 27 31 32 27 44Z",
    ),
    ("", "M28 38C28 24 38 17 50 17C62 17 72 24 72 38C66 30 58 28 50 28C42 28 34 30 28 38Z"),
    ("", "M25 42C22 18 40 6 55 9C72 10 80 26 75 42C62 32 40 32 25 42Z"),
]


def avatar(attrs: Attrs) -> str:
    """A small portrait that's always the same for the same name."""
    name = attrs.get("name", "Someone")
    size = _size(attrs, "size", 40, 400)
    rng = _seed("face", name.strip().lower())
    skin, shade = rng.choice(_SKIN)
    hair = rng.choice(_HAIR[:4] if _SKIN.index((skin, shade)) > 2 else _HAIR)
    style = rng.randrange(len(_HAIRS))
    back, front = _HAIRS[style]
    if style == 7:
        hair = _c("accent")
    ground = _c(rng.choice(["primary", "accent", "success", "warning"]), 0.22)
    shirt = _c(rng.choice(["primary", "accent", "on-background", "success"]))
    beard = (
        f'<path d="M33 50C33 70 42 77 50 77C58 77 67 70 67 50C64 60 58 60 50 60C42 60 36 60 33 50Z" fill="{hair}"/>'
        if style in (0, 1, 6) and rng.random() < 0.4
        else ""
    )
    glasses = (
        '<g fill="none" stroke="#2a2320" stroke-width="1.8"><circle cx="42" cy="48" r="6"/><circle cx="58" cy="48" r="6"/><path d="M48 47h4"/></g>'
        if rng.random() < 0.25
        else ""
    )
    behind = f'<path d="{back}" fill="{hair}"/>' if back else ""
    return (
        f'<svg viewBox="0 0 100 100" width="{size}" height="{size}" role="img" aria-label="{html.escape(name)}" '
        f'class="shrink-0 rounded-full" style="background:{ground}">{behind}'
        f'<path d="M14 104C14 84 30 78 50 78C70 78 86 84 86 104Z" fill="{shirt}"/>'
        f'<path d="M42 66h16v14c-4 6-12 6-16 0Z" fill="{shade}"/>'
        f'<path d="M31 42C31 26 40 22 50 22C60 22 69 26 69 42C69 60 60 72 50 72C40 72 31 60 31 42Z" fill="{skin}"/>'
        f'{beard}<circle cx="42" cy="48" r="2.2" fill="#2a2320"/><circle cx="58" cy="48" r="2.2" fill="#2a2320"/>'
        f'<path d="M44 60c3 3.4 9 3.4 12 0" fill="none" stroke="#2a2320" stroke-width="2" stroke-linecap="round"/>'
        f'{glasses}<path d="{front}" fill="{hair}"/></svg>'
    )


# ── Maps ──────────────────────────────────────────────────────────────────────


def _which(attrs: Attrs, otherwise: str) -> str:
    """Models mix up these three words, and it's always clear what they meant."""
    return attrs.get("type") or attrs.get("name") or attrs.get("kind") or otherwise


def _blob(rng: random.Random, x: float, y: float, size: float) -> str:
    """The outline of a rocky island."""
    corners = [
        (
            x + math.cos(k / 13 * math.tau) * size * rng.uniform(0.62, 1.25),
            y + math.sin(k / 13 * math.tau) * size * rng.uniform(0.5, 0.95),
        )
        for k in range(13)
    ]
    return "M" + "L".join(f"{a:.0f} {b:.0f}" for a, b in corners) + "Z"


def _coast(rng: random.Random, land: str, water: str) -> str:
    """A sea chart: a ragged mainland, islands, and the shallows around them."""
    edge, x = [], 560.0
    for y in range(-20, 541, 20):
        x += rng.uniform(-46, 46) + (585 - x) * 0.18
        edge.append((x, y))
        if rng.random() < 0.28:  # an inlet
            edge += [
                (x + rng.uniform(16, 60), y + 5),
                (x + rng.uniform(20, 64), y + 11),
                (x + rng.uniform(-6, 14), y + 15),
            ]
    outlines = ["M" + "L".join(f"{a:.0f} {b:.0f}" for a, b in edge) + "L840 540V-20Z"]
    for _ in range(17):
        far = rng.random() ** 0.7
        outlines.append(_blob(rng, 40 + far * 480, rng.uniform(20, 480), rng.uniform(6, 34) * (0.5 + far / 1.6)))
    shape = "".join(outlines)
    line = _c("on-background", 0.45)
    out = f'<rect width="800" height="500" fill="{water}"/>'
    for wide, thick in ((74, 0.35), (38, 0.6)):
        out += f'<path d="{shape}" fill="none" stroke="{_c("background", thick)}" stroke-width="{wide}" stroke-linejoin="round"/>'
    out += f'<path d="{shape}" fill="{land}" stroke="{line}" stroke-width="1.6" stroke-linejoin="round"/>'
    for _ in range(26):
        out += f'<text x="{rng.randint(12, 500)}" y="{rng.randint(20, 490)}" font-size="11" fill="{_c("on-background", 0.4)}">{rng.randint(2, 48)}</text>'
    return out


def map_(attrs: Attrs) -> str:
    """A made-up map. It reads as a map and claims to be nowhere."""
    kind = _which(attrs, "city")
    pins, rng = _words(attrs.get("pins", "")), _seed("map", kind, attrs.get("seed", ""), attrs.get("pins", ""))
    land, water = _c("surface-alt"), _c("water")
    shapes = f'<rect width="800" height="500" fill="{land}"/>'
    if kind == "coast":
        shapes = _coast(rng, land, water)
    elif kind == "hills":
        for cx, cy in ((230, 200), (560, 310)):
            for k in range(8, 0, -1):
                pts = [
                    (
                        cx + math.cos(a / 14 * math.tau) * k * (34 + 7 * math.sin(a * 1.3 + cx)),
                        cy + math.sin(a / 14 * math.tau) * k * (24 + 5 * math.cos(a * 1.7 + cy)),
                    )
                    for a in range(14)
                ]
                mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:] + pts[:1], strict=True)]
                d = f"M{mids[-1][0]:.0f} {mids[-1][1]:.0f}" + "".join(
                    f"Q{p[0]:.0f} {p[1]:.0f} {m[0]:.0f} {m[1]:.0f}" for p, m in zip(pts, mids, strict=True)
                )
                shapes += f'<path d="{d}Z" fill="{_c("success", 0.05)}" stroke="{_c("success", 0.4)}" stroke-width="{2.4 if k % 4 == 0 else 1.2}"/>'
        shapes += f'<path d="M0 420C120 380 200 460 330 400S520 200 620 220S740 120 800 60" fill="none" stroke="{_c("accent")}" stroke-width="4" stroke-dasharray="2 10" stroke-linecap="round"/>'
    else:
        tilt = rng.randint(-24, 24)
        streets = "".join(
            f'<path d="M{x} -400V900" stroke-width="{rng.choice([5, 5, 7, 14])}"/>' for x in range(-300, 1100, 62)
        )
        streets += "".join(
            f'<path d="M-400 {y}H1200" stroke-width="{rng.choice([5, 5, 7, 14])}"/>' for y in range(-300, 800, 54)
        )
        parks = "".join(
            f'<rect x="{62 * rng.randint(0, 11)}" y="{54 * rng.randint(0, 8) + 30}" width="{62 * rng.randint(1, 3)}" height="{54 * rng.randint(1, 2)}" fill="{_c("success", 0.22)}"/>'
            for _ in range(4)
        )
        shapes += f'<g transform="rotate({tilt} 400 250)">{parks}<g stroke="{_c("background")}">{streets}</g></g>'
        bend = rng.randint(120, 380)
        shapes += f'<path d="M-20 {bend}C200 {bend - 90} 300 {bend + 130} 520 {bend + 20}S760 {bend - 60} 830 {bend + 60}" fill="none" stroke="{_c("background")}" stroke-width="52"/><path d="M-20 {bend}C200 {bend - 90} 300 {bend + 130} 520 {bend + 20}S760 {bend - 60} 830 {bend + 60}" fill="none" stroke="{water}" stroke-width="42"/>'
    spots, spread = "", max(1, len(pins[:6]))
    for i, pin in enumerate(pins[:6]):
        left = 12 + 76 * (i + 0.5) / spread + rng.uniform(-4, 4)
        top = rng.uniform(26, 74)
        first = i == 0
        spots += (
            f'<div class="absolute flex -translate-x-1/2 -translate-y-full flex-col items-center" style="left:{left:.0f}%;top:{top:.0f}%">'
            f'<span class="whitespace-nowrap rounded px-2 py-1 text-xs font-semibold shadow-md {"bg-primary text-on-primary" if first else "bg-background text-on-background"}">{html.escape(pin)}</span>'
            f'<i class="-mt-1 h-2.5 w-2.5 rotate-45 {"bg-primary" if first else "bg-background"}"></i></div>'
        )
    height = _size(attrs, "height", 0)
    style = f' style="height:{height}px"' if height > 12 else ""
    return (
        f'<div role="img" aria-label="{html.escape(attrs.get("label", "Map"))}" class="relative h-full min-h-[200px] w-full overflow-hidden rounded-lg"{style}>'
        f'<svg viewBox="0 0 800 500" preserveAspectRatio="xMidYMid slice" class="absolute inset-0 h-full w-full" aria-hidden="true">{shapes}</svg>{spots}</div>'
    )


# ── Places ────────────────────────────────────────────────────────────────────


def _hills(rng: random.Random, base: float, rise: float, steps: int, sharp: bool) -> str:
    points = [(1200 * k / steps, base - rng.random() * rise) for k in range(steps + 1)]
    if sharp:
        return "M0 700L" + "L".join(f"{x:.0f} {y:.0f}" for x, y in points) + "L1200 700Z"
    return (
        f"M0 700L0 {points[0][1]:.0f}"
        + _path(points)[1:].replace(f"{points[0][0]:.2f} {points[0][1]:.2f}", "", 1)
        + "L1200 700Z"
    )


def place(attrs: Attrs) -> str:
    """A landscape in the design's own colours, to fill whatever box it's put in."""
    kind = _which(attrs, "hills")
    rng = _seed("place", kind, attrs.get("seed", "1"))
    far, near, sun = "primary", "primary", "accent"
    sky = (
        f'<linearGradient id="sky-{kind}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{_c(far, 0.55 if kind != "night" else 1)}"/>'
        f'<stop offset="1" stop-color="{_c(sun, 0.28)}"/></linearGradient><rect width="1200" height="700" fill="{_c("background")}"/>'
        f'<rect width="1200" height="700" fill="url(#sky-{kind})"/>'
    )
    x, y = rng.randint(720, 960), rng.randint(180, 280)
    out = (
        sky
        + f'<circle cx="{x}" cy="{y}" r="120" fill="{_c(sun, 0.25)}"/><circle cx="{x}" cy="{y}" r="78" fill="{_c(sun)}"/>'
    )

    def layer(d: str, alpha: float) -> str:
        return f'<path d="{d}" fill="{_c("background")}"/><path d="{d}" fill="{_c(near, alpha)}"/>'

    if kind == "sea":
        out += layer(_hills(rng, 430, 90, 7, False), 0.45)
        out += f'<rect y="430" width="1200" height="270" fill="{_c("background")}"/><rect y="430" width="1200" height="270" fill="{_c(near, 0.72)}"/>'
        for k in range(16):
            w = rng.randint(50, 220) * (0.5 + k / 14)
            out += f'<rect x="{x - w / 2 + rng.randint(-40, 40):.0f}" y="{442 + k * 16}" width="{w:.0f}" height="5" rx="2.5" fill="{_c(sun, 0.85 - k * 0.04)}"/>'
        out += f'<path d="M300 560h190l-34 40H338Z" fill="{_c("on-background")}"/><path d="M392 552V400l92 140Z" fill="{_c("surface")}"/><path d="M382 552V430l-66 116Z" fill="{_c("surface-alt")}"/>'
    elif kind == "mountains":
        out += (
            layer(_hills(rng, 430, 260, 9, True), 0.35)
            + layer(_hills(rng, 520, 220, 7, True), 0.6)
            + layer(_hills(rng, 620, 110, 6, False), 0.92)
        )
    elif kind == "city":
        for alpha, low, high, wide in ((0.35, 200, 380, 60), (0.62, 120, 300, 84), (0.95, 70, 210, 110)):
            at = -20
            while at < 1200:
                w, h = rng.randint(wide - 20, wide + 30), rng.randint(low, high)
                out += f'<rect x="{at}" y="{700 - h}" width="{w}" height="{h}" fill="{_c("background")}"/><rect x="{at}" y="{700 - h}" width="{w}" height="{h}" fill="{_c(near, alpha)}"/>'
                if alpha > 0.9:
                    out += "".join(
                        f'<rect x="{at + 16 + 26 * c}" y="{720 - h + 30 * r}" width="11" height="15" fill="{_c(sun, 0.9)}"/>'
                        for c in range((w - 20) // 26)
                        for r in range((h - 20) // 30)
                        if rng.random() < 0.45
                    )
                at += w + rng.randint(0, 14)
    elif kind == "forest":
        for alpha, base, size, count in ((0.35, 480, 150, 26), (0.6, 580, 210, 20), (0.95, 700, 260, 15)):
            out += f'<rect y="{base - 20}" width="1200" height="300" fill="{_c("background")}"/><rect y="{base - 20}" width="1200" height="300" fill="{_c(near, alpha)}"/>'
            for k in range(count):
                cx, s = 1200 * k / count + rng.randint(-20, 30), size * rng.uniform(0.7, 1.15)
                tree = "".join(
                    f"M{cx - s * w:.0f} {base - s * b:.0f}L{cx:.0f} {base - s * t:.0f}L{cx + s * w:.0f} {base - s * b:.0f}Z"
                    for w, b, t in ((0.27, 0, 0.55), (0.21, 0.3, 0.8), (0.14, 0.58, 1))
                )
                out += f'<path d="{tree}" fill="{_c("background")}"/><path d="{tree}" fill="{_c(near, alpha)}"/>'
    elif kind == "night":
        out += "".join(
            f'<circle cx="{rng.randint(0, 1200)}" cy="{rng.randint(0, 420)}" r="{rng.choice([1.5, 2, 3])}" fill="{_c("on-primary", 0.8)}"/>'
            for _ in range(90)
        )
        out += layer(_hills(rng, 540, 160, 6, False), 0.75) + layer(_hills(rng, 640, 90, 5, False), 0.95)
    elif kind == "dunes":
        out += "".join(layer(_hills(rng, 420 + 90 * k, 120, 4, False), 0.25 + 0.22 * k) for k in range(4))
    else:
        out += "".join(layer(_hills(rng, 420 + 80 * k, 110, 6, False), 0.3 + 0.2 * k) for k in range(4))
    return f'<svg viewBox="0 0 1200 700" preserveAspectRatio="xMidYMax slice" class="block h-full w-full" aria-hidden="true">{out}</svg>'


# ── Cloth ─────────────────────────────────────────────────────────────────────


def _tiles() -> dict[str, tuple[int, str]]:
    p, a, b, s = _c("primary"), _c("accent"), _c("background"), _c("on-primary")
    petals = "".join(
        f'<ellipse cx="60" cy="32" rx="9" ry="20" fill="{a}" transform="rotate({k * 45} 60 60)"/>' for k in range(8)
    )
    rays = "".join(f'<path d="M60 60L54 2h12Z" fill="{a}" transform="rotate({k * 30} 60 60)"/>' for k in range(12))
    return {
        # Rings, petals and a chequered edge, the way printed cotton does it
        "capulana": (
            120,
            f'<rect width="120" height="120" fill="{p}"/><circle cx="60" cy="60" r="54" fill="{s}"/><circle cx="60" cy="60" r="48" fill="{p}"/>{petals}<circle cx="60" cy="60" r="13" fill="{s}"/><circle cx="60" cy="60" r="7" fill="{p}"/>'
            + "".join(
                f'<circle cx="{x}" cy="{y}" r="11" fill="{a}"/><circle cx="{x}" cy="{y}" r="5" fill="{s}"/>'
                for x in (0, 120)
                for y in (0, 120)
            ),
        ),
        "sunburst": (
            120,
            f'<rect width="120" height="120" fill="{p}"/>{rays}<circle cx="60" cy="60" r="22" fill="{s}"/><circle cx="60" cy="60" r="14" fill="{p}"/>',
        ),
        "scales": (
            60,
            f'<rect width="60" height="60" fill="{p}"/>'
            + "".join(
                f'<circle cx="{x}" cy="{y}" r="28" fill="{p}" stroke="{s}" stroke-width="2.5"/><circle cx="{x}" cy="{y}" r="16" fill="{a}"/>'
                for y, xs in ((60, (0, 60)), (45, (30,)), (30, (0, 60)), (15, (30,)), (0, (0, 60)))
                for x in xs
            ),
        ),
        "weave": (
            48,
            f'<rect width="48" height="48" fill="{p}"/><path d="M0 0h24v24H0ZM24 24h24v24H24Z" fill="{a}"/><path d="M0 6h24M0 12h24M0 18h24M24 30h24M24 36h24M24 42h24M30 0v24M36 0v24M42 0v24M6 24v24M12 24v24M18 24v24" stroke="{s}" stroke-opacity=".5" stroke-width="2"/>',
        ),
        "waves": (
            80,
            f'<rect width="80" height="80" fill="{p}"/>'
            + "".join(
                f'<path d="M-20 {y}q10-14 20 0t20 0t20 0t20 0t20 0t20 0" fill="none" stroke="{a if y % 40 else s}" stroke-width="4"/>'
                for y in (10, 30, 40, 50, 70)
            ),
        ),
        "terrazzo": (
            120,
            f'<rect width="120" height="120" fill="{_c("surface")}"/>'
            + "".join(
                f'<path d="M{x} {y}l{w} {h}l-{h} {w}l-{w // 2} -{h}Z" fill="{c}"/>'
                for x, y, w, h, c in (
                    (14, 12, 14, 6, p),
                    (60, 20, 10, 12, a),
                    (96, 8, 8, 10, _c("success")),
                    (30, 58, 12, 12, a),
                    (82, 56, 16, 6, p),
                    (16, 96, 10, 8, _c("warning")),
                    (62, 92, 14, 10, p),
                    (104, 92, 8, 8, a),
                )
            ),
        ),
        "checks": (
            40,
            f'<rect width="40" height="40" fill="{b}"/><path d="M0 0h20v40H0Z" fill="{p}" fill-opacity=".35"/><path d="M0 0h40v20H0Z" fill="{p}" fill-opacity=".35"/>',
        ),
        "dots": (24, f'<circle cx="12" cy="12" r="1.8" fill="{_c("border")}"/>'),
        "grid": (40, f'<path d="M40 0H0V40" fill="none" stroke="{_c("border")}" stroke-width="1"/>'),
        "stitches": (
            40,
            f'<rect width="40" height="40" fill="{p}"/><path d="M4 10h14M24 10h14M-6 30h14M14 30h14M34 30h14" stroke="{s}" stroke-width="2.5" stroke-linecap="round" stroke-opacity=".7"/>',
        ),
        "leaves": (
            90,
            f'<rect width="90" height="90" fill="{p}"/>'
            + "".join(
                f'<path d="M{x} {y}c14-18 34-16 40-2c-12 14-30 14-40 2Zm0 0h38" fill="{a}" stroke="{p}" stroke-width="2" transform="rotate({r} {x} {y})"/>'
                for x, y, r in ((10, 24, 0), (52, 60, 40), (30, 78, -70), (72, 20, 80))
            ),
        ),
        "diamonds": (
            60,
            f'<rect width="60" height="60" fill="{a}"/><path d="M30 0L60 30L30 60L0 30Z" fill="{p}"/><path d="M30 12L48 30L30 48L12 30Z" fill="{s}"/><path d="M30 21L39 30L30 39L21 30Z" fill="{a}"/>',
        ),
        "confetti": (
            100,
            f'<rect width="100" height="100" fill="{b}"/>'
            + "".join(
                f'<rect x="{x}" y="{y}" width="14" height="5" rx="2.5" fill="{c}" transform="rotate({r} {x} {y})"/>'
                for x, y, r, c in (
                    (12, 14, 20, p),
                    (52, 10, 80, a),
                    (82, 30, -30, _c("success")),
                    (30, 46, -60, a),
                    (64, 58, 25, p),
                    (12, 78, 70, _c("warning")),
                    (48, 88, -15, _c("success")),
                    (84, 82, 50, a),
                )
            ),
        ),
        "mudcloth": (
            80,
            f'<rect width="80" height="80" fill="{_c("on-background")}"/><g fill="none" stroke="{b}" stroke-width="3" stroke-linecap="round"><path d="M8 8l10 10l10-10M8 22l10 10l10-10M50 8v24M60 8v24M70 8v24M10 50h22M10 60h22M10 70h22"/><path d="M50 50l20 20M70 50l-20 20"/></g>',
        ),
    }


PATTERNS = [
    "capulana",
    "sunburst",
    "scales",
    "weave",
    "waves",
    "terrazzo",
    "checks",
    "dots",
    "grid",
    "stitches",
    "leaves",
    "diamonds",
    "confetti",
    "mudcloth",
]
PLACES = ["hills", "sea", "mountains", "city", "forest", "night", "dunes"]


def pattern(attrs: Attrs) -> str:
    name = _which(attrs, "dots")
    tiles = _tiles()
    size, tile = tiles.get(name, tiles["dots"])
    scale = min(max((_numbers(attrs.get("scale", "1")) or [1])[0], 0.3), 4)
    ident = f"pt-{name}-{str(scale).replace('.', '')}"
    return (
        f'<svg class="block h-full w-full" aria-hidden="true"><defs><pattern id="{ident}" width="{size}" height="{size}" '
        f'patternUnits="userSpaceOnUse" patternTransform="scale({scale})">{tile}</pattern></defs>'
        f'<rect width="100%" height="100%" fill="url(#{ident})"/></svg>'
    )
