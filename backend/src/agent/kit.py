"""The kit: finished pieces a model can ask for by name instead of drawing them.

In a drawing:   <kit-block name="hero-split">{"title": "Paddle further"}</kit-block>
                <kit-chart type="area" values="3,5,9" labels="Mon,Tue,Wed"></kit-chart>
Once stored:    <!--kit:… {what was asked for}-->finished HTML<!--/kit-->

The comment remembers the short form, so the agent reads and edits that and never the
finished HTML, unless somebody has changed the HTML by hand.
"""

from __future__ import annotations

import difflib
import functools
import html
import json
import re
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..config import config
from . import drawn
from .template import render

_BLOCK = re.compile(r"<!--block ([\w-]+)\n(.*?)\n-->\n(.*?)\n<!--/block-->", re.DOTALL)
_ASKED = re.compile(
    r"<kit-([a-z]+)((?:\s+[\w-]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'))?)*)\s*(?:/>|>(.*?)</kit-\1\s*>)",
    re.DOTALL,
)
_ATTR = re.compile(r"([\w-]+)(?:\s*=\s*(\"[^\"]*\"|'[^']*'))?")
_DONE = re.compile(r"<!--kit:([a-z]+) ([0-9a-f]{8}) (\{.*?\})-->(.*?)<!--/kit-->", re.DOTALL)
_ICON = re.compile(r"(<(?:span|i)\b[^>]*class=\"[^\"]*\bicon\b[^\"]*\"[^>]*>)\s*([\w -]+?)\s*(</(?:span|i)>)")
_PHOTO = re.compile(r"<img\b[^>]*\bdata-photo=[^>]*>")
_FOUND = re.compile(r"\s(?:src|data-credit|data-from)=\"[^\"]*\"")

TONES = ("plain", "tint", "brand", "dark")

# Words that say how an icon is drawn, not what it shows.
_HOW = {
    "circle",
    "square",
    "outline",
    "outlined",
    "filled",
    "round",
    "rounded",
    "solid",
    "regular",
    "alt",
    "icon",
    "fa",
    "line",
    "bold",
    "light",
    "thin",
    "small",
    "2",
}


def kit_home() -> Path:
    if config.assets_dir:
        return Path(config.assets_dir) / "kit"
    for parent in Path(__file__).resolve().parents:
        if (parent / "assets" / "kit").is_dir():
            return parent / "assets" / "kit"
    return Path("/app/assets/kit")


@dataclass(frozen=True)
class Block:
    name: str
    group: str
    use: str
    device: str  # any, phone or wide
    sample: dict[str, object]
    template: str

    @property
    def slots(self) -> str:
        return "{" + ", ".join(_shape(k, v) for k, v in self.sample.items() if k != "tone") + "}"


def _shape(key: str, value: object) -> str:
    if isinstance(value, Mapping):
        return f"{key}{{{', '.join(_shape(k, v) for k, v in value.items())}}}"
    if isinstance(value, list):
        first = value[0] if value else ""
        inside = f"{{{', '.join(_shape(k, v) for k, v in first.items())}}}" if isinstance(first, Mapping) else ""
        return f"{key}[{len(value)}]{inside}"
    return key


class Kit:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.blocks: dict[str, Block] = {}
        for file in sorted((home / "blocks").glob("*.html"), key=_order):
            for name, about, template in _BLOCK.findall(file.read_text()):
                told = yaml.safe_load(about)
                self.blocks[name] = Block(
                    name, file.stem.split("-", 1)[-1], told["use"], told.get("device", "any"), told["sample"], template
                )
        self.art = {f.stem: f.read_text().strip() for f in sorted((home / "art").glob("*.svg"))}
        names = home / "icons.txt"
        self.icons = set(names.read_text().split()) if names.exists() else set()
        other = home / "icon-names.txt"
        pairs = (line.split() for line in other.read_text().splitlines()) if other.exists() else ()
        self.also = {p[0]: p[1] for p in pairs if len(p) == 2}
        self.looks: list[dict[str, Any]] = _list(home / "looks.yaml")
        self.recipes: list[dict[str, Any]] = _list(home / "recipes.yaml")

    # ── Names ─────────────────────────────────────────────────────────────────

    def icon(self, name: str) -> str:
        """The nearest icon there is, whatever set the name came from."""
        words = [w for w in re.split(r"[\s_-]+", name.strip().lower()) if w]
        under, dashed = "_".join(words), "-".join(words)
        if not self.icons or under in self.icons:
            return under
        if dashed in self.also:
            return self.also[dashed]
        telling = [w for w in words if w not in _HOW]
        plain = "_".join(telling)
        if plain in self.icons:
            return plain
        if "-".join(telling) in self.also:
            return self.also["-".join(telling)]
        for word in telling:
            if word in self.also or word in self.icons:
                return self.also.get(word, word)
        near = difflib.get_close_matches(plain, self.icons, 1, 0.75)
        return near[0] if near else "circle"

    def look(self, ident: str) -> dict[str, Any] | None:
        return next((x for x in self.looks if x["id"] == ident), None)

    # ── Expanding ─────────────────────────────────────────────────────────────

    def expand(self, source: str) -> tuple[str, list[str]]:
        """Every piece that was asked for, finished. And what couldn't be, in words."""
        trouble: list[str] = []

        def swap(match: re.Match[str]) -> str:
            kind, attrs = match.group(1), _attrs(match.group(2))
            asked: dict[str, object] = dict(attrs)
            if kind == "block":
                try:
                    slots = _loose(match.group(3) or "")
                except ValueError as exc:
                    trouble.append(f"The words for the block {attrs.get('name')!r} aren't valid JSON: {exc}")
                    return ""
                asked = {"block": attrs.get("name", ""), "tone": attrs.get("tone", ""), "words": slots}
            try:
                inside = self._piece(kind, asked)
            except KeyError as exc:
                trouble.append(str(exc.args[0]))
                return ""
            return _wrap(kind, asked, inside)

        out = _ASKED.sub(swap, source)
        return _ICON.sub(lambda m: m.group(1) + self.icon(m.group(2)) + m.group(3), out), trouble

    def _piece(self, kind: str, asked: Mapping[str, object]) -> str:
        if kind == "block":
            name, words = str(asked.get("block", "")), asked.get("words")
            block = self.blocks.get(name)
            if block is None:
                near = difflib.get_close_matches(name, self.blocks, 1, 0.6)
                if not near:
                    raise KeyError(f"There is no block called {name!r}")
                block = self.blocks[near[0]]
            given = words if isinstance(words, Mapping) else {}
            slots = {k: _fit(v, block.sample.get(k)) for k, v in given.items()}
            tones = (asked.get("tone"), given.get("tone"), block.sample.get("tone"))
            slots["tone"] = next((t for t in tones if t in TONES), "plain")
            made = render(block.template, slots)
            # A block can ask for charts and pictures too. Those are part of it, so no comment.
            made = _ASKED.sub(lambda m: self._piece(m.group(1), _attrs(m.group(2))), made)
            return _ICON.sub(lambda m: m.group(1) + self.icon(m.group(2)) + m.group(3), made)
        attrs = {k: str(v) for k, v in asked.items()}
        makers: dict[str, Callable[[drawn.Attrs], str]] = {
            "chart": drawn.chart,
            "map": drawn.map_,
            "avatar": drawn.avatar,
            "place": drawn.place,
            "pattern": drawn.pattern,
            "art": self._art,
        }
        if kind not in makers:
            raise KeyError(f"There is nothing in the kit called kit-{kind}")
        made = makers[kind](attrs)
        if attrs.get("class"):
            tag = "span" if kind == "avatar" else "div"
            made = f'<{tag} class="{html.escape(attrs["class"])}">{made}</{tag}>'
        return made

    def _art(self, attrs: drawn.Attrs) -> str:
        name = attrs.get("name", "")
        if name in self.art:
            return self.art[name]
        if name in drawn.PLACES:
            return drawn.place(attrs)
        if name in drawn.PATTERNS:
            return drawn.pattern(attrs)
        near = difflib.get_close_matches(name, self.art, 1, 0.5)
        if near:
            return self.art[near[0]]
        raise KeyError(f"There is no picture called {name!r} in the kit")

    def write(self, name: str, words: Mapping[str, object], tone: str = "") -> str:
        """A block in its short form."""
        told = f' tone="{tone}"' if tone in TONES else ""
        return f'<kit-block name="{name}"{told}>{json.dumps(words, ensure_ascii=False)}</kit-block>'

    # ── Telling a model what's here ───────────────────────────────────────────

    def catalogue(self, device: str = "desktop") -> str:
        skip = "wide" if device == "phone" else "phone"
        out, group = [], ""
        for block in self.blocks.values():
            if block.device == skip:
                continue
            if block.group != group:
                group = block.group
                out.append(f"\n{group}:")
            out.append(f"- {block.name}: {block.use} {block.slots}")
        return "\n".join(out).strip()

    def picture_names(self) -> str:
        return ", ".join(self.art)


def _order(file: Path) -> tuple[int, str]:
    number = file.stem.split("-", 1)[0]
    return (int(number) if number.isdigit() else 999, file.stem)


def _list(file: Path) -> list[dict[str, Any]]:
    return list(yaml.safe_load(file.read_text())) if file.exists() else []


def _attrs(raw: str) -> dict[str, str]:
    return {m.group(1): html.unescape(m.group(2)[1:-1]) if m.group(2) else "true" for m in _ATTR.finditer(raw or "")}


def _loose(text: str) -> dict[str, object]:
    """JSON, or what a small model thinks is JSON."""
    text = re.sub(r"^```\w*\s*|\s*```$", "", text.strip())
    if not text:
        return {}
    try:
        value = json.loads(text)
    except ValueError:
        # YAML forgives single quotes, bare keys and trailing commas.
        try:
            value = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ValueError(str(exc).splitlines()[0]) from None
    if not isinstance(value, dict):
        raise ValueError("it has to be an object")
    return {str(k): v for k, v in value.items()}


_MAIN = ("label", "title", "name", "text", "value")


def _fit(value: object, sample: object) -> object:
    """Bends what came to what the block expects: a word where a button was meant, and so on."""
    if sample is None or value is None:
        return value
    if isinstance(sample, list):
        items = value if isinstance(value, list) else [value]
        if isinstance(value, str) and sample and isinstance(sample[0], str):
            items = [w.strip() for w in value.split(",")]
        return [_fit(v, sample[0]) for v in items] if sample else items
    if isinstance(sample, Mapping):
        if isinstance(value, Mapping):
            return {k: _fit(v, sample.get(k)) for k, v in value.items()}
        if isinstance(value, list):
            return _fit(value[0], sample) if value else None
        if value in ("", False):
            return None
        return {next((k for k in _MAIN if k in sample), next(iter(sample))): value}
    if isinstance(value, Mapping):
        return next((value[k] for k in _MAIN if k in value), next(iter(value.values()), ""))
    if isinstance(value, list) and isinstance(sample, str):
        return ",".join(str(v) for v in value) if re.search(r"\d,", sample) else ", ".join(map(str, value))
    return value


def _mark(inside: str) -> str:
    """Notices a change by hand. Photos arrive later, so they don't count as one."""
    plain = _PHOTO.sub(lambda m: _FOUND.sub("", m.group(0)), inside)
    plain = re.sub(r"\saria-current=\"page\"|\s+", "", plain)
    return f"{zlib.crc32(plain.encode()):08x}"


def _wrap(kind: str, asked: Mapping[str, object], inside: str) -> str:
    told = json.dumps(asked, ensure_ascii=False).replace("--", "-\\u002d")
    return f"<!--kit:{kind} {_mark(inside)} {told}-->{inside}<!--/kit-->"


def collapse(code: str) -> str:
    """The short form again, for reading and editing."""

    def swap(match: re.Match[str]) -> str:
        kind, mark, told, inside = match.groups()
        if _mark(inside) != mark:
            return inside
        asked = json.loads(told)
        if kind == "block":
            tone = f' tone="{asked["tone"]}"' if asked.get("tone") else ""
            return (
                f'<kit-block name="{asked["block"]}"{tone}>{json.dumps(asked["words"], ensure_ascii=False)}</kit-block>'
            )
        attrs = "".join(f' {k}="{html.escape(str(v))}"' for k, v in asked.items())
        return f"<kit-{kind}{attrs}></kit-{kind}>"

    short = _DONE.sub(swap, code)
    return _PHOTO.sub(lambda m: _FOUND.sub("", m.group(0)), short)


@functools.lru_cache(maxsize=1)
def the_kit() -> Kit:
    return Kit(kit_home())
