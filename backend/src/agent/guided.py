"""Guided mode, for small models.

A small model can't plan an app, write good HTML and judge pictures. It can choose from a short list
and write words that suit a product. So here the code does the planning, from recipes and looks made
by hand, and the model only makes small choices and fills in one block at a time.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import structlog

from . import app, page
from . import stitch as stitching
from .desk import Screen
from .director import as_state
from .edits import NotFound
from .kit import Block, the_kit
from .llm import Message, ModelError, read_json
from .paint import Hands

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]

_WRITER = """\
You write the words for the screens of a product. You get an example of one part of a page, written for a different \
product, as JSON. Write the same JSON for this product: same keys, same kind of values, about the same lengths and the \
same number of items. Change every word. Keep "goto" to names from the list of screens. "photo" is two or three plain \
English words for what's in the picture. "icon" is a Material Symbols name. Use real-sounding names, places and numbers, \
short plain sentences, and the language the person writes in. No slogans. Reply with the JSON only."""

_BLOCK = re.compile(r"<kit-block name=\"([\w-]+)\"[^>]*>(.*?)</kit-block>", re.DOTALL)
_SHARED = {"topbar", "topbar-centered", "topbar-search", "sidebar", "sidebar-rail", "phone-tabs"}
_FOOT = {"footer-columns", "footer-big-name", "footer-line"}


async def _json(h: Hands, system: str, asked: str, most: int = 2500, pictures: list[bytes] | None = None) -> Json:
    messages = [Message("system", system), Message("user", asked, pictures or [])]
    for turn in range(3):
        reply = await h.ask(messages, most=most, as_json=turn < 2, effort="none")
        try:
            told = read_json(reply.text)
            if told:
                return told
        except ValueError:
            pass
        messages = [
            *messages[:2],
            Message("assistant", reply.text[:1500]),
            Message("user", "Reply with valid JSON only."),
        ]
    return {}


def fitting(entries: list[Json], words: str, most: int) -> list[Json]:
    """Those whose description shares the most words with what was asked."""
    asked = set(re.findall(r"[a-zà-ÿ]{3,}", words.lower()))
    asked = {w.rstrip("s") for w in asked} - {"app", "website", "site", "mobile", "phone"}

    def score(entry: Json) -> float:
        total = 0.0
        for suits in entry["for"]:
            parts = {w.rstrip("s") for w in str(suits).lower().split()} - {"app", "website"}
            if parts and parts <= asked:
                total += 1 + len(parts)
            elif parts & asked:
                total += 0.4
        return total

    return sorted(entries, key=score, reverse=True)[:most]


class Guided:
    def __init__(self, h: Hands) -> None:
        self.h, self.run, self.desk, self.kit = h, h.run, h.desk, the_kit()

    async def work(self, asked: str, chosen: bool) -> None:
        if self.desk.chosen:
            await self._change(asked)
        else:
            await self._start(asked, chosen)

    # ── A new project ─────────────────────────────────────────────────────────

    async def _start(self, asked: str, chosen: bool) -> None:
        phone = self.desk.device == "phone"
        await self.run.busy("Planning the screens")
        recipes = [r for r in self.kit.recipes if (r.get("device") == "phone") == phone]
        recipes = fitting(recipes, asked, 4)
        looks = fitting(self.kit.looks, asked, 9)
        plan = await _json(
            self.h,
            "You plan the screens of a product. Reply with JSON only.",
            "\n".join(
                [
                    f"The person asked for: {asked}",
                    "",
                    "Choose the plan that fits best and change its screens to suit. Plans:",
                    *(
                        f"- {r['id']} (for {', '.join(map(str, r['for'][:5]))}): "
                        + ", ".join(s["name"] for s in r["screens"])
                        for r in recipes
                    ),
                    "" if chosen else "Looks:",
                    *([] if chosen else [f"- {x['id']}: {x['design']['idea']}" for x in looks]),
                    "",
                    'Reply like this: {"product": "short product name", "icon": "a Material Symbols name", "plan": "id", '
                    + ("" if chosen else '"look": "id", ')
                    + '"currency": "how amounts are written there, like €12.50", "facts": ["six short facts the screens share: names of people or things, amounts, dates"], '
                    '"screens": [{"name": "Home", "icon": "a Material Symbols name", "job": "what people do here, one sentence"}, …]}',
                    "Use the same number of screens as the plan, in the same order. Names are one to three words.",
                ]
            ),
        )
        recipe = next((r for r in recipes if r["id"] == plan.get("plan")), recipes[0])
        if plan.get("product") and self.desk.name in ("", "New Project", "Untitled"):
            await self.desk.call_it(self.h.change, str(plan["product"]))
        if not chosen:
            from .directions import make_design

            wanted = str(plan.get("look"))
            look = wanted if self.kit.look(wanted) else str(looks[0]["id"])
            design = await make_design(look, {})
            await self.desk.restyle(self.h.change, design)
            await self.run.tell(
                "design",
                name=design.name,
                idea=design.idea,
                colors=design.colors,
                fonts=design.fonts.model_dump(),
                vars=page.design_vars(design),
                product=self.desk.name,
                device=self.desk.device,
            )

        told: list[Any] = plan["screens"] if isinstance(plan.get("screens"), list) else []
        screens: list[Json] = []
        for i, base in enumerate(recipe["screens"][:4]):
            mine = told[i] if i < len(told) and isinstance(told[i], dict) else {}
            name = str(mine.get("name") or base["name"])[:28]
            # Small models sometimes name a screen after a piece that's on it: "Header", "Days".
            pieces = {w for b in base["blocks"] for w in (b, b.removeprefix("phone-"))}
            if name.lower().replace(" ", "-") in pieces or name.lower() in {s["name"].lower() for s in screens}:
                name = base["name"]
            screens.append(
                {
                    "name": name,
                    "job": str(mine.get("job") or ""),
                    "icon": str(mine.get("icon") or ""),
                    "blocks": base["blocks"],
                }
            )
        names = [s["name"] for s in screens]
        self.h.planned = names
        await self.run.tell("plan", screens=names)
        await self._shared(screens, names, str(plan.get("icon") or "circle"))

        about = f"The product: {self.desk.name}. The person asked for: {asked}\nScreens: {', '.join(names)}"
        if plan.get("currency"):
            about += f"\nMoney is always written like {plan['currency']}."
        if isinstance(plan.get("facts"), list):
            about += "\nTrue on every screen: " + "; ".join(str(f) for f in plan["facts"][:8])
        done = await asyncio.gather(*(self._screen(s, about, names) for s in screens), return_exceptions=True)
        self.h.planned = []
        await self.desk.in_order(names)
        failed = [str(r) for r in done if isinstance(r, BaseException)]
        if len(failed) == len(screens):
            raise next(r for r in done if isinstance(r, BaseException))
        dead = await app.check(self.desk)
        if dead:
            await self.run.busy("Stitching the screens together")
            await stitching.mend(self.desk, self.h.change, dead, boldly=True)
        look_names = [str(x["name"]) for x in looks if x["design"]["name"] != self.desk.design.name][:3]
        summary = f"{self.desk.name} has {len(names) - len(failed)} screens: {', '.join(names)}. It works: press play and use it."
        if failed:
            summary += " Not everything worked: " + " ".join(dict.fromkeys(failed))
        await self._done(
            summary,
            [
                {
                    "guess": f"The look “{self.desk.design.name}” suits it",
                    "instead": [f"Use the look {n}" for n in look_names],
                }
            ],
            [f"Change the words on {names[0]}", "Make the colours stronger"],
        )

    async def _shared(self, screens: list[Json], names: list[str], icon: str) -> None:
        """The header and footer need no model: the names of the screens are all there is to them."""
        used = {b for s in screens for b in s["blocks"]}
        brand, main = {"name": self.desk.name, "icon": self.kit.icon(icon)}, names[1] if len(names) > 1 else names[0]
        places = [{"label": n, "goto": n, "icon": self._icon(s)} for n, s in zip(names, screens, strict=True)]
        links = [{"label": n, "goto": n} for n in names]
        written: dict[str, Json] = {
            "topbar": {"brand": brand, "links": links[:4], "button": {"label": main, "goto": main}},
            "topbar-centered": {"brand": brand, "left": links[:2], "right": links[2:4]},
            "topbar-search": {"brand": brand, "links": links, "search": "Search"},
            "sidebar": {"tone": "tint", "brand": brand, "links": places},
            "sidebar-rail": {"tone": "dark", "icon": brand["icon"], "links": places},
            "footer-columns": {"tone": "dark", "brand": brand, "columns": [{"title": self.desk.name, "links": links}]},
            "footer-big-name": {"tone": "brand", "name": self.desk.name, "links": links},
            "footer-line": {"left": self.desk.name, "links": links},
        }
        for block in [b for b in self.kit.blocks if b in used & (_SHARED | _FOOT)]:
            holders = [s["name"] for s in screens if block in s["blocks"]]
            tabs = [p for p in places if p["goto"] in holders]
            if len(tabs) < 2:
                tabs = [p for p, s in zip(places, screens, strict=True) if p in tabs or "bag" in s["blocks"]]
            words = written.get(block) or {"tabs": tabs if len(tabs) > 1 else places[:3]}
            part = "footer" if block in _FOOT else "nav"
            if part in self.desk.parts:
                continue
            code, _ = self.kit.expand(self.kit.write(block, words))
            await self.desk.set_part(self.h.change, part, code)
            await self.run.tell("part", name=part, screens=[])

    def _icon(self, screen: Json) -> str:
        """The model's choice if it exists, or one that goes with the name."""
        for wanted in (screen["name"], screen["icon"]):
            found = self.kit.icon(wanted) if wanted else "circle"
            if found != "circle":
                return found
        return "grid_view"

    async def _screen(self, told: Json, about: str, names: list[str]) -> None:
        name, device = told["name"], self.desk.device
        await self.run.tell("drawing", screen=name, id=None, device=device, take_of=None)
        pieces: list[str] = []
        beside = "<aside" in self.desk.parts.get("nav", "")
        async with self.h._room:
            for block_name in told["blocks"]:
                block = self.kit.blocks[block_name]
                if block_name in _SHARED:
                    pieces.append("<!--part:nav-->")
                elif block_name in _FOOT:
                    pieces.append("<!--part:footer-->")
                else:
                    await self.run.busy(f"Writing {name}")
                    before = "; ".join(w for w in (_headline(p) for p in pieces) if w)
                    words = await self._words(
                        block,
                        f"{about}\nThis screen: {name}. {told['job']}"
                        + (f"\nAlready on it: {before}. Don't repeat that." if before else ""),
                        names,
                    )
                    if words:
                        pieces.append(self.kit.write(block_name, words))
                shown = page.fill_parts("\n".join(_arranged(pieces, beside)), self.desk.parts, name)
                await self.run.ink(name, self.kit.expand(shown)[0])
            screen, _, _ = await self.h._put(
                name, "<body>\n" + "\n".join(_arranged(pieces, beside)) + "\n</body>", device=device, note="Drawn"
            )
        await self.run.ink(name, None)
        await self.h.show(screen, "Drawn")

    async def _words(self, block: Block, about: str, names: list[str], now: Json | None = None, wish: str = "") -> Json:
        example = now or {k: v for k, v in block.sample.items() if k != "tone"}
        asked = f"{about}\n\nThe part of the page: {block.use}\n"
        asked += (
            f"What it says now:\n{json.dumps(example, ensure_ascii=False)}\n\nThe person wants: {wish}\nReply with the whole JSON, changed."
            if now
            else f"The example:\n{json.dumps(example, ensure_ascii=False)}"
        )
        words = await _json(self.h, _WRITER, asked)
        words = {k: v for k, v in words.items() if k in block.sample}
        if not now and _same(words, example):
            return {}
        fixed = _links(words, names)
        assert isinstance(fixed, dict)
        # Numbers in charts are easy to lose. Better the example's than none.
        return {
            **{k: v for k, v in example.items() if k in ("values", "labels", "type", "tone", "map", "place")},
            **fixed,
        }

    # ── A change ──────────────────────────────────────────────────────────────

    async def _change(self, asked: str) -> None:
        await self.run.busy("Reading what's there")
        pointed = self.run.asked.pointed
        screens = [s for s in self.desk.chosen if s.ours]
        look = next((x for x in self.kit.looks if str(x["name"]).lower() in asked.lower()), None)
        if look:
            return await self._restyle({"look": look["id"]})
        blocks = {s.name: [m.group(1) for m in _BLOCK.finditer(self.h.source(s))] for s in screens}
        told = await _json(
            self.h,
            "You decide what kind of change somebody asked for. Reply with JSON only.",
            "\n".join(
                [
                    as_state(self.desk),
                    "",
                    "Blocks on each screen, numbered from 1:",
                    *(f"- {n}: " + ", ".join(f"{i} {b}" for i, b in enumerate(bs, 1)) for n, bs in blocks.items()),
                    "",
                    f"They asked: {asked}",
                    f"They have {self.run.asked.screen} selected." if self.run.asked.screen else "",
                    f"They pointed at: {pointed.get('text', '')[:200]}" if pointed else "",
                    "",
                    "Choose one and fill it in:",
                    '{"do": "design", "change": {"colors": {"primary": "#…"}, "radius": "…", "headline_font": "…", "buttons": "pill"}}',
                    '{"do": "words", "screen": "…", "block": 1}',
                    '{"do": "add_block", "screen": "…", "after": 1, "new": "block name"}',
                    '{"do": "remove_block", "screen": "…", "block": 1}',
                    '{"do": "add_screen", "name": "…", "job": "…", "blocks": ["…"]}',
                    '{"do": "answer", "text": "…"}',
                    "",
                    "Block names: "
                    + ", ".join(
                        b.name
                        for b in self.kit.blocks.values()
                        if (b.device == "phone") == (self.desk.device == "phone")
                    ),
                ]
            ),
        )
        do = told.get("do")
        if do == "design" and isinstance(told.get("change"), dict):
            return await self._restyle(told["change"])
        if do == "add_screen" and told.get("name"):
            known = [b for b in told.get("blocks") or [] if b in self.kit.blocks and b not in _SHARED | _FOOT][:6]
            ends = ["<!--part:nav-->"] if "nav" in self.desk.parts else []
            names = [s.name for s in screens] + [str(told["name"])]
            shape = {
                "name": str(told["name"])[:28],
                "job": str(told.get("job") or asked),
                "blocks": [
                    *(["topbar"] if ends and self.desk.device != "phone" else []),
                    *(known or ["page-title"]),
                    *(["footer-line"] if "footer" in self.desk.parts else []),
                    *(["phone-tabs"] if ends and self.desk.device == "phone" else []),
                ],
            }
            await self._screen(
                shape, f"The product: {self.desk.name}. The person asked: {asked}\nScreens: {', '.join(names)}", names
            )
            return await self._done(
                f"{shape['name']} is there. Nothing leads to it yet.", [], [f"Add a link to {shape['name']}"]
            )
        screen = self.desk.find(str(told.get("screen") or self.run.asked.screen or "")) or (
            screens[0] if screens else None
        )
        if do in ("words", "add_block", "remove_block") and screen and screen.ours:
            return await self._block(screen, do, told, asked)
        await self._done(
            str(told.get("text") or "I'm not sure what to change. Say which screen, and what should be different."),
            [],
            [],
        )

    async def _restyle(self, change: Json) -> None:
        from .director import Director, Mistake

        director = Director(self.h, {}, {})
        try:
            design, _ = await director.apply_design(change)
        except (Mistake, ValueError) as exc:
            return await self._done(f"That didn't work: {exc}", [], [])
        await director._recheck()
        await self._done(f"Every screen follows the new design, “{design.name}”.", [], ["Go back to how it was"])

    async def _block(self, screen: Screen, do: str, told: Json, asked: str) -> None:
        source = self.h.source(screen)
        found = list(_BLOCK.finditer(source))
        names = [s.name for s in self.desk.chosen]
        about = f"The product: {self.desk.name}. Screens: {', '.join(names)}\nThis screen: {screen.name}: {page.outline(screen.code)[:300]}"
        try:
            at = int(told.get("block") or told.get("after") or 1)
        except (TypeError, ValueError):
            at = 1
        if not found:
            raise ModelError(
                f"{screen.name} isn't made of blocks this model can change. Choose a stronger model for it."
            )
        spot = found[min(max(at, 1), len(found)) - 1]
        if do == "remove_block":
            source, note = source[: spot.start()] + source[spot.end() :], "Took a part away"
        elif do == "add_block":
            block = (
                self.kit.blocks.get(str(told.get("new")))
                or self.kit.blocks["phone-list" if screen.device == "phone" else "features-list"]
            )
            words = await self._words(block, f"{about}\nThe person asked: {asked}", names)
            source = f"{source[: spot.end()]}\n{self.kit.write(block.name, words)}{source[spot.end() :]}"
            note = "Added a part"
        else:
            block = self.kit.blocks[spot.group(1)]
            words = await self._words(block, about, names, read_json(spot.group(2)), asked)
            source, note = (
                source[: spot.start(2)] + json.dumps(words, ensure_ascii=False) + source[spot.end(2) :],
                "Changed the words",
            )
        try:
            await self.h.rewrite(screen, source, note)
        except NotFound as exc:
            raise ModelError(str(exc)) from None
        await self._done(f"{note} on {screen.name}.", [], [])

    async def _done(self, summary: str, guesses: list[Json], ideas: list[str]) -> None:
        await self.run.summarise(summary)
        await self.run.tell("done", text=summary, guesses=guesses, next=ideas)


def _arranged(pieces: list[str], beside: bool) -> list[str]:
    """Side navigation goes beside everything else, not above it."""
    if not beside or not pieces or pieces[0] != "<!--part:nav-->":
        return pieces
    return ['<div class="lg:flex">', pieces[0], '<main class="min-w-0 flex-1">', *pieces[1:], "</main>", "</div>"]


def _headline(piece: str) -> str:
    found = re.search(r'"title": "([^"]+)"', piece)
    return found.group(1) if found else ""


def _same(words: Json, example: Json) -> bool:
    """Whether a lazy model handed the example back."""
    told = [v for v in words.values() if isinstance(v, str) and len(v) > 12]
    return bool(told) and all(v in example.values() for v in told)


def _links(value: Any, names: list[str], depth: int = 0) -> Any:
    """Links only lead to screens that exist."""
    if isinstance(value, list):
        return [_links(v, names, depth + 1) for v in value]
    if not isinstance(value, dict):
        return value
    out = {k: _links(v, names, depth + 1) for k, v in value.items()}
    if "goto" in out:
        wanted = str(out["goto"]).lower()
        near = next((n for n in names if n.lower() == wanted or n.lower() in wanted or wanted in n.lower()), None)
        out["goto"] = near or names[min(1, len(names) - 1)]
    return out
