"""Three ways it could go, shown before anything is drawn for real."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

import structlog
from pydantic import ValidationError

from . import fonts, page, prompts
from .design import Design, readable, tidy
from .eyes import eyes
from .kit import the_kit
from .llm import Message, ModelError, read_json
from .paint import Hands

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]

_FRONT = ("openings",)
_WORK = (
    "work-header",
    "stats",
    "chart-main",
    "table",
    "board",
    "map-list",
    "front-page",
    "product-grid",
    "inbox",
    "week",
)


@dataclass
class Direction:
    name: str
    idea: str
    design: Design
    code: str
    opening: str  # the block it opens with, for the painter's brief
    shot: str = ""
    height: int = 0


def opening_blocks(device: str) -> str:
    kit = the_kit()
    fit = [
        b
        for b in kit.blocks.values()
        if (
            b.device == "phone" and b.name != "phone-tabs"
            if device == "phone"
            else b.group in _FRONT or b.name in _WORK
        )
    ]
    return "\n".join(f"- {b.name}: {b.use} {b.slots}" for b in fit)


async def make_design(kit_look: str, change: Json) -> Design:
    """A look from the kit with some of it changed. What doesn't make sense is left as it was."""
    look = the_kit().look(kit_look) or the_kit().looks[0]
    design = Design.model_validate(look["design"])
    chosen = {}
    for part in ("headline", "body"):
        family = change.get(f"{part}_font")
        if family and await fonts.exists(str(family)):
            chosen[part] = str(family)
    for key, value in {**tidy(change, design), "fonts": chosen}.items():
        try:
            design = design.changed({key: value})
        except ValidationError:
            continue
    return readable(design)[0]


async def think_of(h: Hands, opening: str, pictures: list[bytes], looks: list[Json]) -> list[Direction]:
    system = prompts.DIRECTIONS.format(looks=prompts.outline_of_looks(looks), blocks=opening_blocks(h.desk.device))
    system += "\n\n" + prompts.TASTE + "\n\n" + prompts.WORDS
    await h.run.busy("Thinking of three directions")
    messages = [Message("system", system), Message("user", opening, pictures)]
    told: Json = {}
    for _ in range(2):
        reply = await h.ask(messages, most=9000, as_json=True)
        try:
            told = read_json(reply.text)
            if told.get("directions"):
                break
        except ValueError:
            pass
        messages += [
            Message("assistant", reply.text),
            Message("user", "That wasn't JSON in the form I asked for. Try again."),
        ]
    if told.get("name"):
        await h.desk.call_it(h.change, str(told["name"]))
    made = await asyncio.gather(*(_draw(h, d) for d in (told.get("directions") or [])[:3] if isinstance(d, dict)))
    found = [d for d in made if d]
    if not found:
        raise ModelError("The model couldn't come up with directions. Try again, or choose another model.")
    return found


async def _draw(h: Hands, told: Json) -> Direction | None:
    kit = the_kit()
    try:
        change = told.get("design") if isinstance(told.get("design"), dict) else {}
        design = await make_design(str(told.get("look")), change or {})
        design = design.changed(
            {"name": str(told.get("name") or design.name), "idea": str(told.get("idea") or design.idea)}
        )
        block, words = str(told.get("block")), told.get("words")
        phone = h.desk.device == "phone"
        if block not in kit.blocks:
            block = "phone-welcome" if phone else "hero-split"
        pieces = [kit.write(block, words if isinstance(words, dict) else {}, str(told.get("tone") or ""))]
        if not phone and not block.startswith(("work-", "stats", "chart", "table")):
            bar = "topbar-centered" if block in ("front-page", "product-grid", "hero-cloth") else "topbar"
            pieces.insert(0, kit.write(bar, {"brand": {"name": h.desk.name}}))
        body, _ = kit.expand("<body>" + "\n".join(pieces) + "</body>")
        code = page.assemble(await h.photos.fill(body), design, {}, h.desk.name)
        direction = Direction(design.name, design.idea, design, code, block)
        look = await eyes.look(code, h.desk.device)
        if look:
            name = f"direction-{uuid.uuid4().hex}.jpg"
            shots = h.desk.folder / "shots"
            shots.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread((shots / name).write_bytes, look.picture)
            direction.shot, direction.height = name, look.height
        return direction
    except (ValidationError, ValueError, KeyError) as exc:
        logger.info("directions.dropped", error=repr(exc)[:200])
        return None


async def choose(h: Hands, opening: str, pictures: list[bytes], looks: list[Json]) -> str:
    """Shows them, waits, and says in words what was chosen."""
    asked = opening
    while True:
        found = await think_of(h, asked, pictures, looks)
        answer = await h.run.ask(
            kind="directions",
            text="Which way should it go?",
            options=[
                {
                    "name": d.name,
                    "text": d.idea,
                    "shot": d.shot,
                    "height": d.height,
                    "code": "" if d.shot else d.code,
                    "colors": d.design.colors,
                    "fonts": d.design.fonts.model_dump(),
                }
                for d in found
            ],
        )
        choice, words = answer.get("choice"), str(answer.get("text") or "").strip()
        if isinstance(choice, int) and 0 <= choice < len(found):
            d = found[choice]
            await h.desk.restyle(h.change, d.design)
            await h.run.tell(
                "design",
                name=d.design.name,
                idea=d.design.idea,
                colors=d.design.colors,
                fonts=d.design.fonts.model_dump(),
                vars=page.design_vars(d.design),
                product=h.desk.name,
                device=h.desk.device,
            )
            return (
                f"They chose the direction “{d.name}”: {d.idea} Its design is already set, so don't call set_design unless "
                f"you improve on it. What they saw opened with the block {d.opening}."
                + (f" They added: {words}" if words else "")
            )
        if not words:
            return "They'd rather you choose the direction yourself."
        asked = f"{opening}\n\nYou showed {', '.join(d.name for d in found)}. They said: {words}\nShow three new ones."
