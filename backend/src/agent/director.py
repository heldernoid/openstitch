"""The director: talks with the person, decides, sends painters to work, and judges what comes back."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import structlog
from pydantic import ValidationError

from . import app, fonts, page, prompts
from . import stitch as stitching
from .design import Design, tidy
from .desk import Desk, Screen
from .edits import NotFound, swap
from .eyes import Look
from .kit import collapse, the_kit
from .llm import Call, Message, ModelError, Tool
from .paint import Hands, OverLimit, design_words, plain, serious

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]
MOST_TURNS = 40


@dataclass
class Result:
    text: str
    pictures: list[bytes] = field(default_factory=list)
    about: str = ""
    over: bool = False


class Mistake(ValueError):
    """Something the model can put right itself, told in words."""


def _object(properties: Json, required: list[str] | None = None) -> Json:
    return {"type": "object", "properties": properties, "required": required or []}


def _words(description: str, **more: Any) -> Json:
    return {"type": "string", "description": description, **more}


# After these, everything is pressed again before the work counts as done.
_CHANGES = {"draw_screens", "edit_screen", "redraw_screen", "set_part", "stitch", "rename_screen", "remove_screen"}

_SCREEN = _words("Name of the screen")
_DEVICE = _words("Leave out for the project's own", enum=list(page.DEVICES))
_DESIGN: Json = {
    "colors": {
        "type": "object",
        "description": "Hex by name: background, surface, surface-alt, on-background, on-surface, muted, border, "
        "primary, primary-hover, on-primary, accent, on-accent, success, warning, error. Only those you change.",
        "additionalProperties": {"type": "string"},
    },
    "headline_font": _words("A Google Font"),
    "body_font": _words("A Google Font"),
    "radius": _words("Corners, like 0px, 8px or 20px"),
    "weight": {"type": "integer", "description": "Headline weight, 300 to 900"},
    "tracking": _words("Headline letter spacing", enum=["tight", "normal", "wide"]),
    "case": _words("Headline case", enum=["none", "uppercase"]),
    "buttons": _words("Button shape", enum=["soft", "pill", "square"]),
    "shadow": _words("Card shadow", enum=["none", "soft", "lifted", "hard"]),
    "line": _words("Card and field lines", enum=["none", "thin", "thick"]),
    "space": _words("Room in sections", enum=["tight", "normal", "airy"]),
    "notes": _words("Anything else painters must keep to: how photos look, what's drawn, what never to do"),
}

TOOLS = [
    Tool(
        "set_design",
        "Sets the design of the whole project, or changes part of it. Every screen follows at once.",
        _object(
            {
                "product": _words("What the product is called. Only for a new project"),
                "device": _words("What the project is for. Only for a new project", enum=list(page.DEVICES)),
                "look": _words("A look from the list to start from. Leave out to start from the design as it is"),
                "name": _words("Two or three words for this design"),
                "idea": _words("The one idea behind it, in a sentence"),
                **_DESIGN,
            }
        ),
    ),
    Tool(
        "set_part",
        "Writes a part that screens share, such as the header (nav) or footer. Every screen that has it changes.",
        _object(
            {
                "name": _words("nav, footer, or another short name"),
                "html": _words(
                    "The HTML, or a kit block. Give links data-goto; the current screen is marked by itself"
                ),
            },
            ["name", "html"],
        ),
    ),
    Tool(
        "draw_screens",
        "Draws new screens, side by side. You get back pictures and what was measured.",
        _object(
            {
                "screens": {
                    "type": "array",
                    "items": _object(
                        {
                            "name": _words("Short name, as people would say it"),
                            "brief": _words(
                                "What it's for, what's on it from top to bottom with real content, which layout or blocks, "
                                "which shared parts, and which screens it leads to"
                            ),
                            "device": _DEVICE,
                        },
                        ["name", "brief"],
                    ),
                },
            },
            ["screens"],
        ),
    ),
    Tool(
        "read_screen",
        "Shows the HTML of a screen, with kit pieces in their short form. Read before you edit.",
        _object({"screen": _SCREEN}, ["screen"]),
    ),
    Tool(
        "edit_screen",
        "Changes parts of a screen and leaves the rest alone. You get back a picture.",
        _object(
            {
                "screen": _SCREEN,
                "changes": {
                    "type": "array",
                    "items": _object(
                        {
                            "find": _words("Text exactly as in read_screen, long enough to be there only once"),
                            "put": _words("What goes there instead"),
                            "everywhere": {"type": "boolean", "description": "Change every place it's found"},
                        },
                        ["find", "put"],
                    ),
                },
                "note": _words("What changed, for the person, in a few plain words"),
            },
            ["screen", "changes", "note"],
        ),
    ),
    Tool(
        "redraw_screen",
        "Draws an existing screen again from a new brief.",
        _object(
            {
                "screen": _SCREEN,
                "brief": _words("A full brief, including what must stay"),
                "device": _DEVICE,
            },
            ["screen", "brief"],
        ),
    ),
    Tool(
        "stitch",
        "Makes controls work without redrawing: say what a button, link or tab does when it's pressed. "
        "Works on shared parts too, and every control with the same words gets the same.",
        _object(
            {
                "stitches": {
                    "type": "array",
                    "items": _object(
                        {
                            "screen": _SCREEN,
                            "press": _words("The words on the control, or its aria-label"),
                            "does": {
                                "type": "object",
                                "description": 'data-… attributes and their values, like {"goto": "Trips"}, '
                                '{"open": "new-trip"}, {"add": "bag", "say": "In your bag"} or {"press": ""}',
                                "additionalProperties": {"type": "string"},
                            },
                            "also": _words("HTML to add to the screen for it, such as the <dialog> it opens"),
                        },
                        ["screen", "press", "does"],
                    ),
                }
            },
            ["stitches"],
        ),
    ),
    Tool(
        "try_it",
        "Uses the finished app like a person would, in a real browser, and tells you what happened at every step. "
        "You get a picture of where it ended.",
        _object(
            {
                "start": _words("Screen to start on"),
                "steps": {
                    "type": "array",
                    "description": "Up to twelve, in order. Each does one thing",
                    "items": _object(
                        {
                            "press": _words("Words on what to press"),
                            "type": _words("What to type"),
                            "into": _words("The field to type into, by its label"),
                            "go": _words("Or go straight to a screen"),
                            "expect": _words("Words that should be on the screen afterwards"),
                        }
                    ),
                },
            },
            ["steps"],
        ),
    ),
    Tool(
        "look",
        "Looks at screens as they are now, if you like at another size.",
        _object(
            {
                "screens": {"type": "array", "items": _SCREEN},
                "device": _DEVICE,
            },
            ["screens"],
        ),
    ),
    Tool(
        "make_takes",
        "Draws two or three different versions of a screen next to it, for the person to choose from.",
        _object(
            {
                "screen": _SCREEN,
                "takes": {
                    "type": "array",
                    "items": _object(
                        {
                            "name": _words("Two or three words that say what's different"),
                            "brief": _words("A full brief"),
                        },
                        ["name", "brief"],
                    ),
                },
            },
            ["screen", "takes"],
        ),
    ),
    Tool(
        "rename_screen",
        "Gives a screen another name. Links follow.",
        _object({"screen": _SCREEN, "name": _words("The new name")}, ["screen", "name"]),
    ),
    Tool("remove_screen", "Takes a screen away. Only when asked to.", _object({"screen": _SCREEN}, ["screen"])),
    Tool("how_to", "Reads one of the guides listed under Guides.", _object({"guide": _words("Its name")}, ["guide"])),
    Tool(
        "ask",
        "Asks the person something and waits. Only when a wrong guess would waste everything.",
        _object(
            {
                "question": _words("One plain question"),
                "options": {"type": "array", "items": {"type": "string"}, "description": "Two to four short answers"},
            },
            ["question", "options"],
        ),
    ),
    Tool(
        "suggest_rule",
        "When the person corrects you in a way that will hold for everything, offers to remember it.",
        _object({"rule": _words("The rule in one sentence, as an instruction")}, ["rule"]),
    ),
    Tool(
        "finish",
        "Ends the work and tells the person about it.",
        _object(
            {
                "summary": _words("Two or three short sentences: what's there now, and anything that didn't work"),
                "guesses": {
                    "type": "array",
                    "description": "What you decided without being told, that they may want otherwise",
                    "items": _object(
                        {
                            "guess": _words("What you assumed, short"),
                            "instead": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "One to three other choices, each written as a request to you",
                            },
                        },
                        ["guess", "instead"],
                    ),
                },
                "next": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Two or three things worth doing next, each written as a request to you",
                },
            },
            ["summary"],
        ),
    ),
]


class Director:
    def __init__(self, hands: Hands, guides: dict[str, str], about: dict[str, str]) -> None:
        self.h = hands
        self.run, self.desk = hands.run, hands.desk
        self.guides, self.guide_list = guides, about
        self.messages: list[Message] = []
        self.checked = False
        self.changed = False
        self.dead: list[Json] = []

    # ── The loop ──────────────────────────────────────────────────────────────

    async def work(self, opening: str, pictures: list[bytes]) -> None:
        self.messages = [Message("system", self._instructions()), Message("user", opening, pictures)]
        silent = 0
        for _ in range(MOST_TURNS):
            await self.run.busy("Thinking")
            told = ""

            async def heard(kind: str, words: str) -> None:
                nonlocal told
                if kind == "text":
                    told += words
                    if len(told) < 400:
                        await self.run.busy(told.strip())

            reply = await self.h.ask(self.messages, TOOLS, most=12_000, heard=heard)
            self.messages.append(Message("assistant", reply.text, calls=reply.calls))
            if reply.text and reply.calls:
                await self.run.tell("said", text=reply.text)
            if not reply.calls:
                steered = self.run.heard()
                if steered:
                    self.messages.append(Message("user", "\n".join(steered)))
                    continue
                if not reply.text and silent < 2:
                    silent += 1
                    self.messages.append(Message("user", "Go on: use a tool, or call finish."))
                    continue
                await self._done(reply.text or "Done.", [], [])
                return
            over = await self._answer(reply.calls)
            if over:
                return
            for words in self.run.heard():
                self.messages.append(Message("user", f"The person says, while you're working: {words}"))
        await self._done("I stopped here, because this was taking very long. Tell me what to go on with.", [], [])

    async def _answer(self, calls: list[Call]) -> bool:
        """Does what was asked for, side by side where it can, and in order where it must."""
        results: dict[str, Result] = {}
        for group in _groups(calls):
            done = await asyncio.gather(*(self._do(c) for c in group))
            results.update({c.id: r for c, r in zip(group, done, strict=True)})
        over = False
        for call in calls:
            result = results[call.id]
            if result.about:
                self._forget(result.about)
            self.messages.append(Message("tool", result.text, result.pictures, answers=call.id, about=result.about))
            over = over or result.over
        return over

    def _forget(self, about: str) -> None:
        """Only the newest picture of a screen is worth carrying along."""
        names = set(about.split("|"))
        for message in self.messages:
            if message.pictures and message.about and names >= set(message.about.split("|")):
                message.pictures = []
                message.text += "\n(The pictures are out of date.)"

    async def _do(self, call: Call) -> Result:
        doers: dict[str, Callable[[Json], Awaitable[Result]]] = {
            "set_design": self._set_design,
            "set_part": self._set_part,
            "draw_screens": self._draw,
            "read_screen": self._read,
            "edit_screen": self._edit,
            "redraw_screen": self._redraw,
            "stitch": self._stitch,
            "try_it": self._try,
            "look": self._look,
            "make_takes": self._takes,
            "rename_screen": self._rename,
            "remove_screen": self._remove,
            "how_to": self._how_to,
            "ask": self._ask,
            "suggest_rule": self._rule,
            "finish": self._finish,
        }
        if call.broken:
            return Result(f"That didn't work: {call.broken}.")
        if call.name not in doers:
            return Result(f"There is no tool called {call.name}. There are: {', '.join(doers)}.")
        if call.name in _CHANGES:
            self.changed = True
        try:
            return await doers[call.name](call.arguments)
        except (Mistake, NotFound) as exc:
            return Result(f"That didn't work: {exc}")
        except ValidationError as exc:
            return Result("That didn't work: " + "; ".join(e["msg"] for e in exc.errors()))
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            logger.info("director.bad_call", tool=call.name, error=repr(exc))
            return Result(f"The arguments for {call.name} aren't right ({exc!r}). Check what it needs.")

    # ── Design ────────────────────────────────────────────────────────────────

    async def _set_design(self, a: Json) -> Result:
        design, moved = await self.apply_design(a)
        said = f"The design is now:\n{design_words(self.desk)}"
        if moved:
            said += "\nMoved so text can be read: " + "; ".join(moved)
        if self.desk.chosen:
            said += f"\nAll {len(self.desk.chosen)} screens follow it already."
            said += await self._recheck()
        return Result(said)

    async def apply_design(self, a: Json) -> tuple[Design, list[str]]:
        design = self.desk.design
        if a.get("look"):
            look = the_kit().look(str(a["look"]))
            if look is None:
                raise Mistake(f"There is no look called {a['look']!r}. Choose one from the list, or leave it out.")
            design = Design.model_validate(look["design"])
        patch = tidy(a, design)
        patch.pop("fonts", None)
        chosen = {k: a[f"{k}_font"] for k in ("headline", "body") if a.get(f"{k}_font")}
        for family in chosen.values():
            if not await fonts.exists(str(family)):
                raise Mistake(f"Google Fonts doesn't have {family!r}. Choose another.")
        if chosen:
            patch["fonts"] = chosen
        design = design.changed(patch)
        if a.get("device") and not self.desk.chosen:
            await self.desk.use_device(str(a["device"]))
        if a.get("product"):
            await self.desk.call_it(self.h.change, str(a["product"]))
        moved = await self.desk.restyle(self.h.change, design)
        design = self.desk.design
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
        return design, moved

    async def _recheck(self) -> str:
        """After every screen changed at once: new pictures, and whether anything broke."""
        screens = [s for s in self.desk.chosen if s.ours]
        await self.run.busy("Checking every screen")
        await asyncio.gather(*(self.h.look(s) for s in screens))
        for s in screens:
            await self.h.show(s, "Restyled")
        wrong = [f"{s.name}: {p}" for s in screens for p in serious(s.problems)]
        return "\nMeasured afterwards:\n" + "\n".join(wrong[:12]) if wrong else ""

    async def _set_part(self, a: Json) -> Result:
        name = "".join(c for c in str(a["name"]).lower().replace(" ", "-") if c.isalnum() or c == "-")
        code = page.body_of(str(a["html"])).split("\n", 1)[1].rsplit("\n", 1)[0]
        code, trouble = the_kit().expand(code)
        code = await self.h.photos.fill(code, self.desk.parts.get(name, ""))
        using = await self.desk.set_part(self.h.change, name, code)
        await self.run.tell("part", name=name, screens=[s.name for s in using])
        said = f"The shared part {name!r} is ready. Painters put it in with <!--part:{name}-->."
        if using:
            said += f" It changed on {', '.join(s.name for s in using)}."
            await asyncio.gather(*(self.h.look(s) for s in using))
            for s in using:
                await self.h.show(s, f"New {name}")
        return Result(said + _listed(trouble))

    # ── Screens ───────────────────────────────────────────────────────────────

    async def _draw(self, a: Json) -> Result:
        wanted = [w for w in a["screens"] if isinstance(w, dict) and w.get("name")]
        if not wanted:
            raise Mistake("Say which screens to draw, each with a name and a brief.")
        if len(wanted) > 8:
            raise Mistake("Eight screens at once is the most. Draw the most important ones first.")
        there = [w["name"] for w in wanted if self.desk.find_exact(str(w["name"]))]
        if there:
            raise Mistake(f"{', '.join(there)} already exist. Use redraw_screen or edit_screen for those.")
        if not self.desk.has_design:
            raise Mistake("Call set_design first, so all screens look like one product.")
        self.h.planned = [str(w["name"]) for w in wanted]
        await self.run.tell("plan", screens=self.h.planned)
        done = await asyncio.gather(
            *(self.h.paint(str(w["name"]), str(w.get("brief") or w["name"]), device=w.get("device")) for w in wanted),
            return_exceptions=True,
        )
        self.h.planned = []
        await self.desk.in_order([str(w["name"]) for w in wanted])
        return await self._report([str(w["name"]) for w in wanted], done)

    async def _report(self, names: list[str], done: Sequence[Any]) -> Result:
        lines, pictures, good = [], list[bytes](), list[str]()
        for name, result in zip(names, done, strict=True):
            if isinstance(result, OverLimit):
                raise result
            if isinstance(result, ModelError):
                await self.run.ink(name, None)
                await self.run.tell("not_drawn", screen=name, text=str(result))
                lines.append(f"{name}: not drawn. {result}")
            elif isinstance(result, BaseException):
                raise result
            else:
                screen, look = result
                good.append(screen.name)
                lines.append(self._about(screen, look, len(pictures)))
                if look and self.h.model.sees:
                    pictures += look.for_model()[: 1 if len(names) > 3 else 2]
        if not good:
            raise ModelError(str(next(r for r in done if isinstance(r, ModelError))))
        lines += self._loose_ends()
        lines += await self._pressed()
        return Result("\n".join(lines), pictures, "|".join(good))

    def _about(self, screen: Screen, look: Look | None, at: int) -> str:
        said = (
            f"{screen.name}: drawn, {screen.height}px tall."
            if look
            else f"{screen.name}: drawn, but nobody could look at it."
        )
        if look and self.h.model.sees:
            said += f" Its picture is number {at + 1}."
        wrong = [p for p in screen.problems]
        return said + (" Measured: " + " ".join(wrong[:6]) if wrong else " Nothing measured wrong." if look else "")

    def _loose_ends(self) -> list[str]:
        dead = self.desk.dead_links()
        return [
            f"“{to}” is linked from {', '.join(places)} but there's no such screen." for to, places in dead.items()
        ][:8]

    async def _pressed(self) -> list[str]:
        """Presses everything on every screen, stitches what's obvious, and tells what still does nothing."""
        await self.run.busy("Trying every button")
        dead = await app.check(self.desk)
        if dead is None:
            return []
        links = {d["label"] for d in dead if "isn't a screen" in d["why"]}
        self.dead = await stitching.mend(self.desk, self.h.change, dead)
        lines = [d for d in self.dead if d["label"] not in links or not self._loose_ends()]
        out = []
        if lines:
            out.append("Pressed everything. These do nothing yet (stitch them, or make them plain text):")
            out.append(app.summary(lines))
        alone = stitching.adrift(self.desk)
        if alone:
            out.append(f"Nothing leads to {', '.join(alone)}.")
        return out

    async def _stitch(self, a: Json) -> Result:
        wanted, wrong = a["stitches"], list[str]()
        done: dict[str, list[str]] = {}
        await self.run.busy("Stitching the screens together")
        for s in wanted if isinstance(wanted, list) else [wanted]:
            words = str(s.get("press") or "")
            try:
                name = str(s["screen"])
                if name in self.desk.parts:
                    code = stitching.stitch(self.desk.parts[name], words, s["does"])
                    changed = await self.desk.set_part(self.h.change, name, code)
                else:
                    also, trouble = the_kit().expand(str(s.get("also") or ""))
                    wrong += trouble
                    changed = await stitching.put_stitch(
                        self.desk, self.h.change, self._need(name), words, s["does"], also
                    )
                for screen in changed:
                    done.setdefault(screen.id, []).append(words)
            except (Mistake, NotFound) as exc:
                wrong.append(f"“{words}” on {s.get('screen')}: {exc}")
        for ident, words_ in done.items():
            await self.run.tell("stitched", id=ident, screen=self.desk.screens[ident].name, what=words_[:8])
        if not done:
            raise Mistake("Nothing was stitched. " + " ".join(wrong))
        said = [f"Stitched {sum(len(w) for w in done.values())} controls on {len(done)} screens."]
        said += [f"Not stitched, {w}" for w in wrong]
        return Result("\n".join([*said, *self._loose_ends(), *await self._pressed()]))

    async def _try(self, a: Json) -> Result:
        steps = [s for s in a["steps"] if isinstance(s, dict)]
        await self.run.busy("Using it like a person would")
        got = await app.use(self.desk, steps, str(a.get("start") or ""))
        if got is None:
            return Result("There's no browser here to try it in.")
        await self.run.tell("tried", steps=got["told"])
        said = "\n".join([*got["told"], *(f"A script failed. {e}" for e in got["errors"]), f"It ended on {got['at']}."])
        return Result(said, [got["picture"]] if self.h.model.sees and got["picture"] else [], "try")

    def _need(self, name: Any) -> Screen:
        screen = self.desk.find(str(name))
        if screen is None:
            raise Mistake(
                f"There is no screen called {name!r}. There are: {', '.join(s.name for s in self.desk.chosen) or 'none yet'}."
            )
        if not screen.ours:
            raise Mistake(
                f"{screen.name} is an older {screen.framework} screen. It can only be drawn again, with redraw_screen."
            )
        return screen

    async def _read(self, a: Json) -> Result:
        name = str(a["screen"])
        if name in self.desk.parts:
            return Result(collapse(self.desk.parts[name]))
        return Result(self.h.source(self._need(name)))

    async def _edit(self, a: Json) -> Result:
        name, changes = str(a["screen"]), a["changes"]
        if isinstance(changes, dict):
            changes = [changes]
        if name in self.desk.parts:
            code = collapse(self.desk.parts[name])
            for c in changes:
                code = swap(code, str(c["find"]), str(c["put"]), bool(c.get("everywhere")))
            return await self._set_part({"name": name, "html": code})
        screen = self._need(name)
        source, wrong = self.h.source(screen), []
        for c in changes:
            try:
                source = swap(source, str(c["find"]), str(c["put"]), bool(c.get("everywhere")))
            except NotFound as exc:
                wrong.append(f"{str(c['find'])[:80]!r}: {exc}")
        if len(wrong) == len(changes):
            hint = ""
            if "<!--part:" in source:
                hint = f" Shared parts are edited by their own name: {', '.join(self.desk.parts)}."
            raise Mistake("None of the changes fit. " + " ".join(wrong) + hint)
        await self.run.busy(f"Changing {screen.name}")
        screen, look = await self.h.rewrite(screen, source, str(a.get("note") or "Changed"))
        pictures = look.for_model()[:2] if look and self.h.model.sees else []
        said = [self._about(screen, look, 0).replace("drawn", "changed", 1)]
        said += [f"Not changed, {w}" for w in wrong] + self._loose_ends()
        return Result("\n".join(said), pictures, screen.name)

    async def _redraw(self, a: Json) -> Result:
        screen = self.desk.find(str(a["screen"]))
        if screen is None:
            return await self._draw(
                {"screens": [{"name": a["screen"], "brief": a["brief"], "device": a.get("device")}]}
            )
        done = await asyncio.gather(
            self.h.paint(screen.name, str(a["brief"]), device=a.get("device"), over=screen), return_exceptions=True
        )
        return await self._report([screen.name], done)

    async def _look(self, a: Json) -> Result:
        if not self.h.model.sees:
            return Result(
                "You can't see pictures. Rely on what's measured: "
                + " ".join(
                    f"{s.name}: {'; '.join(s.problems) or 'nothing wrong'}." for s in map(self._need, a["screens"])
                )
            )
        screens = [self._need(n) for n in a["screens"]][:6]
        await self.run.busy("Looking at " + ", ".join(s.name for s in screens))
        looks = await asyncio.gather(*(self.h.look(s, a.get("device")) for s in screens))
        lines, pictures = [], list[bytes]()
        for screen, look in zip(screens, looks, strict=True):
            if look is None:
                lines.append(f"{screen.name}: there's no browser here to look with.")
                continue
            problems = " ".join(p.line() for p in look.problems) or "Nothing measured wrong."
            lines.append(f"{screen.name}, {look.width}px wide: picture {len(pictures) + 1}. {problems}")
            pictures += look.for_model()[: 3 if len(screens) == 1 else 1]
        device = a.get("device") or "own size"
        await self.run.tell(
            "looked",
            screens=[s.name for s in screens],
            device=device,
            problems=[plain(p) for s in screens for p in serious(s.problems)][:6],
        )
        return Result(
            "\n".join(lines), pictures, "|".join(s.name for s in screens) if device == "own size" else f"{device}"
        )

    async def _takes(self, a: Json) -> Result:
        screen, takes = self._need(a["screen"]), a["takes"][:3]
        names = [str(t["name"])[:40] for t in takes]
        await self.run.tell("plan", screens=names, takes_of=screen.name)
        done = await asyncio.gather(
            *(
                self.h.paint(
                    name,
                    str(t["brief"]),
                    device=screen.device,
                    take_of=screen.id,
                    note=f"Another take of {screen.name}",
                )
                for name, t in zip(names, takes, strict=True)
            ),
            return_exceptions=True,
        )
        result = await self._report(names, done)
        result.text += "\nThe person can keep one of them. Finish now, and say in a few words how they differ."
        return result

    async def _rename(self, a: Json) -> Result:
        screen = self._need(a["screen"])
        old = screen.name
        await self.desk.rename(self.h.change, screen, str(a["name"]))
        await self.run.tell("renamed", id=screen.id, before=old, screen=screen.name)
        return Result(f"{old} is now called {screen.name}, and links follow.")

    async def _remove(self, a: Json) -> Result:
        screen = self._need(a["screen"])
        await self.desk.remove(self.h.change, screen)
        await self.run.tell("removed", id=screen.id, screen=screen.name)
        return Result("\n".join([f"{screen.name} is gone.", *self._loose_ends()]))

    # ── Talking ───────────────────────────────────────────────────────────────

    async def _how_to(self, a: Json) -> Result:
        wanted = str(a["guide"]).strip().lower()
        for name, words in self.guides.items():
            if name.lower() == wanted:
                await self.run.busy(f"Reading “{name}”")
                return Result(words)
        raise Mistake(f"There's no guide called {a['guide']!r}. There are: {', '.join(self.guides)}.")

    async def _ask(self, a: Json) -> Result:
        options = [str(o) for o in a.get("options") or []][:4]
        answer = await self.run.ask(kind="choice", text=str(a["question"]), options=[{"name": o} for o in options])
        choice = answer.get("choice")
        said = options[choice] if isinstance(choice, int) and 0 <= choice < len(options) else ""
        return Result(
            f"They answered: {' '.join(filter(None, [said, answer.get('text')])) or 'whatever you think is best'}"
        )

    async def _rule(self, a: Json) -> Result:
        await self.run.tell("rule", text=str(a["rule"])[:300])
        return Result("Offered. They can keep it as a rule if they like.")

    async def _finish(self, a: Json) -> Result:
        if self.changed:
            loose = [*self._loose_ends(), *await self._pressed()]
            if loose and not self.checked:
                self.checked = True
                return Result(
                    "Not yet, it has to work first:\n" + "\n".join(loose) + "\nUse stitch for these. Give each what it "
                    "would really do, or draw the screen if it matters. Then finish."
                )
        steered = self.run.heard()
        if steered:
            return Result("Not yet. The person just said: " + " ".join(steered))
        guesses = [g for g in a.get("guesses") or [] if isinstance(g, dict) and g.get("guess")]
        await self._done(str(a["summary"]), guesses[:4], [str(n) for n in a.get("next") or []][:3])
        return Result("Done.", over=True)

    async def _done(self, summary: str, guesses: list[Json], ideas: list[str]) -> None:
        await self.run.summarise(summary)
        dead = [{"screen": d["screen"], "label": d["label"]} for d in self.dead][:12]
        await self.run.tell("done", text=summary, guesses=guesses, next=ideas, dead=dead)

    # ── What it knows ─────────────────────────────────────────────────────────

    def _instructions(self) -> str:
        kit = the_kit()
        names = "; ".join(f"{b.name} ({b.use.split('.')[0].lower()})" for b in kit.blocks.values())
        parts = [prompts.DIRECTOR, prompts.TASTE, prompts.WORDS]
        parts.append(
            "# The kit\nPainters have finished blocks to build with, and draw the rest themselves. Name the blocks you want in "
            "your briefs. For shared parts you can write a block yourself, like "
            '<kit-block name="topbar">{"brand": {"name": "…", "icon": "…"}, "links": [{"label": "…", "goto": "…"}], '
            '"button": {"label": "…", "goto": "…"}}</kit-block>\n' + names
        )
        parts.append(
            "Blocks for shared parts, with their slots:\n"
            + "\n".join(
                f"- {b.name}: {b.use} {b.slots}"
                for b in kit.blocks.values()
                if b.group == "navigation" or b.name == "phone-tabs"
            )
        )
        parts.append(
            "# Looks\nComplete designs to start from. Change what the product needs: it should end up as its own, not as the "
            "look.\n" + prompts.outline_of_looks(kit.looks)
        )
        if self.guide_list:
            parts.append("# Guides\n" + "\n".join(f"- {k}: {v}" for k, v in self.guide_list.items()))
        return "\n\n".join(parts)


def _groups(calls: list[Call]) -> list[list[Call]]:
    """Runs of calls that can be done at the same time. The design comes before what's drawn with it."""
    together = {"set_part", "read_screen", "look", "how_to", "redraw_screen"}
    out: list[list[Call]] = []
    for call in sorted(calls, key=lambda c: {"set_design": 0, "set_part": 1, "finish": 3}.get(c.name, 2)):
        if out and call.name in together and out[-1][0].name == call.name:
            out[-1].append(call)
        else:
            out.append([call])
    return out


def _listed(trouble: list[str]) -> str:
    return "\n" + "\n".join(trouble) if trouble else ""


def as_state(desk: Desk) -> str:
    """The project as it stands, for the start of a run."""
    lines = [f"Project: {desk.name}, for {desk.device}."]
    if desk.has_design:
        lines.append("Design:\n" + design_words(desk))
    if desk.parts:
        lines.append("Shared parts: " + ", ".join(desk.parts))
    if desk.chosen:
        lines.append("Screens:")
        for s in desk.chosen:
            links = ", ".join(page.gotos(s.code)[:8])
            wrong = f" Measured: {' '.join(serious(s.problems)[:3])}" if serious(s.problems) else ""
            lines.append(
                f"- {s.name} ({s.device}): {page.outline(s.code)[:300]}{f' | leads to {links}' if links else ''}{wrong}"
            )
        takes = [
            f"{t.name} (of {desk.screens[t.take_of].name})" for t in desk.screens.values() if t.take_of in desk.screens
        ]
        if takes:
            lines.append("Other takes, not chosen yet: " + ", ".join(takes))
    else:
        lines.append("There are no screens yet.")
    return "\n".join(lines)
