"""Real photos for real subjects, with credit to whoever took them.

A drawing says what it wants: <img data-photo="kayak calm lake" alt="…">. First we look on our own
shelf, assets/kit/photos.yaml, where every photo was chosen by eye. Wikimedia Commons is next.
"""

from __future__ import annotations

import asyncio
import functools
import html
import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
import structlog
import yaml

from .kit import kit_home

logger: structlog.BoundLogger = structlog.get_logger()

_IMG = re.compile(r"<img\b[^>]*\bdata-photo=(\"[^\"]*\"|'[^']*')[^>]*>")
_FOUND = re.compile(r"\s(?:src|data-credit|data-from)=\"[^\"]*\"")
_SRC = re.compile(r"<img\b[^>]*?\ssrc=\"(https:[^\"]+)\"[^>]*\bdata-photo=")
_API = "https://commons.wikimedia.org/w/api.php"
_AGENT = {"User-Agent": "OpenStitch/1.0 (self-hosted design tool)"}
_DULL = set(
    "a an the of in on at with and for from by to photo picture image shot view beautiful modern close up "
    "fresh new small big little warm cosy cozy natural traditional local happy smiling young nice".split()
)
# A yellow flower isn't a yellow fabric, and a stone cheese isn't a stone fort: these never make a match by themselves.
_LOOKS = set(
    "red orange yellow green blue purple pink brown black white grey gray gold dark light bright colourful "
    "colorful patterned textured striped handmade vintage old rustic glazed stone wooden wall window door room rim "
    "table hand hands open shutter shutters stand standing".split()
)
_SAME = {
    "woman": "portrait-woman",
    "women": "portrait-woman",
    "female": "portrait-woman",
    "girl": "portrait-woman",
    "man": "portrait-man",
    "men": "portrait-man",
    "male": "portrait-man",
    "boy": "portrait-man",
    "ocean": "sea",
    "seaside": "coast",
    "shore": "coast",
    "coastline": "coast",
    "beaches": "beach",
    "cafe": "coffee",
    "café": "coffee",
    "espresso": "coffee",
    "latte": "coffee",
    "cooking": "cook",
    "chef": "cook",
    "meal": "food",
    "dish": "food",
    "dinner": "food",
    "lunch": "food",
    "cuisine": "food",
    "textile": "fabric",
    "cloth": "fabric",
    "woods": "forest",
    "trees": "forest",
    "wood": "wooden",
    "peaks": "mountain",
    "hills": "mountain",
    "bike": "bicycle",
    "cycling": "bicycle",
    "cyclist": "bicycle",
    "jogging": "running",
    "run": "running",
    "runner": "running",
    "boat": "boat",
    "sailboat": "sailing",
    "yacht": "sailing",
    "paddle": "kayak",
    "paddling": "kayak",
    "canoe": "kayak",
    "house": "home",
    "apartment": "home",
    "interior": "interior",
    "team": "people",
    "friends": "people",
    "group": "people",
    "physician": "doctor",
    "clinic": "doctor",
    "hospital": "doctor",
    "puppy": "dog",
    "kitten": "cat",
    "town": "city",
    "urban": "city",
    "skyline": "city",
    "street": "street",
    "computer": "laptop",
    "desk": "desk",
    "workspace": "desk",
}


@dataclass
class Photo:
    url: str  # 1280 wide
    by: str
    licence: str
    page: str
    words: str = ""
    wide: bool = True


def _stems(text: str) -> set[str]:
    out = set()
    for word in re.findall(r"[a-zà-ÿ]+", text.lower()):
        if word in _DULL:
            continue
        word = _SAME.get(word, word)
        out.add(re.sub(r"(?:ies|es|ing|s)$", "", word) if len(word) > 4 and "-" not in word else word)
    return out


class Photos:
    def __init__(self, shelf: Path, kept: Path | None = None) -> None:
        told = yaml.safe_load(shelf.read_text()) if shelf.exists() else []
        self.shelf = [Photo(**p) for p in told or []]
        self._stems = [_stems(p.words) for p in self.shelf]
        self._heads = [_stems(p.words.split()[0]) for p in self.shelf]
        self._subjects = [_stems(" ".join(p.words.split()[:2])) for p in self.shelf]
        self._kept_at = kept
        self._kept: dict[str, list[dict[str, object]]] = {}
        if kept and kept.exists():
            try:
                self._kept = json.loads(kept.read_text())
            except ValueError:
                pass
        self._turn = asyncio.Lock()
        self._last = self._quiet_until = 0.0

    def on_shelf(self, words: str, used: set[str], enough: float = 0.55) -> Photo | None:
        """The photo that fits best. Below the usual mark, only one that is of a thing that was asked for."""
        wanted = _stems(words)
        if not wanted:
            return None
        things = wanted - _stems(" ".join(_LOOKS)) or wanted
        best, score = None, 0.0
        for photo, stems, subject, head in zip(self.shelf, self._stems, self._subjects, self._heads, strict=True):
            both = len(wanted & stems)
            if enough < 0.55 and not things & subject:
                continue
            shared = things & stems
            # One word in common isn't enough when it's only the setting: sticks in water aren't an elephant in water.
            if not shared or (len(shared) == 1 and shared != things and not shared & head):
                continue
            # What it's a photo of comes first. What else is in it counts, but less.
            about = 0.12 if wanted & subject else -0.12
            got = both / len(wanted) + about + 0.02 * both - (0.45 if photo.url in used else 0) - 0.002 * len(stems)
            if got > score:
                best, score = photo, got
        return best if score >= enough else None

    async def find(self, words: str, used: set[str]) -> Photo | None:
        found = self.on_shelf(words, used)
        if found is None:
            for photo in await self._search(words):
                if photo.url not in used:
                    found = photo
                    break
        # Another photo of the same thing is better than none. A photo of something else isn't.
        return found or self.on_shelf(words, set(), 0.2)

    async def _search(self, words: str) -> list[Photo]:
        key = " ".join(sorted(_stems(words)))
        if not key:
            return []
        if key in self._kept:
            return [Photo(**p) for p in self._kept[key]]  # type: ignore[arg-type]
        async with self._turn:
            if time.monotonic() < self._quiet_until:
                return []
            await asyncio.sleep(max(0.0, self._last + 0.4 - time.monotonic()))
            try:
                found = await _commons(words)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.info("photos.search_failed", error=str(exc)[:120])
                self._quiet_until = time.monotonic() + 30
                return []
            finally:
                self._last = time.monotonic()
        self._kept[key] = [asdict(p) for p in found]
        if self._kept_at:
            self._kept_at.parent.mkdir(parents=True, exist_ok=True)
            self._kept_at.write_text(json.dumps(self._kept))
        return found

    async def fill(self, code: str, before: str = "", elsewhere: set[str] | None = None) -> str:
        """Gives every <img data-photo> its photo.

        What was already on the page keeps the photo it had, and no photo shows up twice, here or
        on the screens in `elsewhere`.
        """
        had: dict[str, list[str]] = {}
        for match in _IMG.finditer(before):
            found = _FOUND.findall(match.group(0))
            if any(f.startswith(" src=") for f in found):
                had.setdefault(match.group(1)[1:-1], []).append("".join(found))
        used = set(elsewhere or ())
        used |= {html.unescape(m) for m in _SRC.findall(before)} | {html.unescape(m) for m in _SRC.findall(code)}
        told: dict[int, str] = {}
        for match in _IMG.finditer(code):
            if ' src="' in match.group(0):
                continue
            words = match.group(1)[1:-1]
            if had.get(words):
                told[match.start()] = had[words].pop(0)
                continue
            photo = await self.find(html.unescape(words), used)
            if photo is None:
                continue
            used.add(photo.url)
            credit = html.escape(f"{photo.by}, {photo.licence}")
            told[match.start()] = (
                f' src="{html.escape(photo.url)}" data-credit="{credit}" data-from="{html.escape(photo.page)}"'
            )

        def put(match: re.Match[str]) -> str:
            return "<img" + told[match.start()] + match.group(0)[4:] if match.start() in told else match.group(0)

        return _IMG.sub(put, code)


def photos_in(code: str) -> set[str]:
    return {html.unescape(m) for m in _SRC.findall(code)}


async def _commons(words: str) -> list[Photo]:
    async with httpx.AsyncClient(timeout=8, headers=_AGENT) as client:
        titles: list[str] = []
        for extra in ("intitle:unsplash", 'incategory:"Quality images" filetype:bitmap'):
            for _ in range(3):
                answer = await client.get(
                    _API,
                    params={
                        "action": "query",
                        "format": "json",
                        "list": "search",
                        "srnamespace": 6,
                        "srlimit": 6,
                        "srsearch": f"{words} {extra}",
                    },
                )
                told = answer.json()
                if "error" not in told:
                    titles += [hit["title"] for hit in told["query"]["search"]]
                    break
                await asyncio.sleep(0.8)
            if titles:
                break
        if not titles:
            return []
        answer = await client.get(
            _API,
            params={
                "action": "query",
                "format": "json",
                "titles": "|".join(titles[:12]),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 1280,
                "iiextmetadatafilter": "LicenseShortName|Artist",
            },
        )
        pages = {p["title"]: p for p in answer.json()["query"]["pages"].values()}
    out = []
    for title in titles:
        info = (pages.get(title, {}).get("imageinfo") or [None])[0]
        if not info or info["mime"] != "image/jpeg" or info["width"] < 1200 or info["height"] > info["width"] * 1.8:
            continue
        about = info.get("extmetadata", {})
        by = re.sub(r"<[^>]+>|\s+", " ", about.get("Artist", {}).get("value", "")).strip()
        out.append(
            Photo(
                info["thumburl"].split("?")[0],
                by[:80] or "Unknown",
                about.get("LicenseShortName", {}).get("value", ""),
                info["descriptionurl"],
                words,
                info["width"] >= info["height"],
            )
        )
    return out


def credits(code: str) -> list[dict[str, str]]:
    """Who took the photos on a page. CC licences ask for this wherever the page is shown."""
    out: dict[str, dict[str, str]] = {}
    for match in re.finditer(r"<img\b[^>]*\bdata-credit=\"([^\"]*)\"[^>]*\bdata-from=\"([^\"]*)\"", code):
        out[match.group(2)] = {"credit": html.unescape(match.group(1)), "page": html.unescape(match.group(2))}
    return list(out.values())


@functools.lru_cache(maxsize=4)
def the_photos(kept: Path | None = None) -> Photos:
    return Photos(kit_home() / "photos.yaml", kept)
