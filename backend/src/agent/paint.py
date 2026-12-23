"""Painters: each draws one screen, watches it appear, and repairs what it got wrong."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

import structlog

from . import drawn, page, prompts
from .desk import Change, Desk, Screen
from .edits import has_blocks, swap_blocks
from .eyes import Look, eyes
from .kit import collapse, the_kit
from .llm import LLM, Message, Model, ModelError, Reply, Tool
from .photos import Photos, photos_in
from .runs import Run

logger: structlog.BoundLogger = structlog.get_logger()

_BRIDGE_WAIT = 0.25  # seconds between updates of a drawing on the canvas
_MINOR = {"press", "picture"}
_KIT_OPEN = re.compile(r"<kit-([a-z]+)\b(?:(?!</kit-\1\s*>).)*\Z", re.DOTALL)


class OverLimit(Exception):
    """The person set a limit, and it was reached and not raised."""


@dataclass
class Hands:
    """What a run works with: who thinks, where to draw, and what it may cost."""

    run: Run
    desk: Desk
    llm: LLM
    model: Model
    photos: Photos
    change: Change
    limit: float = 2.0
    style: str = "free"  # how much painters draw themselves: free or kit
    rules: list[str] = field(default_factory=list)
    at_once: int = 4
    planned: list[str] = field(default_factory=list)  # screens that are about to exist

    def __post_init__(self) -> None:
        self._room = asyncio.Semaphore(self.at_once)
        self._limit_lock = asyncio.Lock()

    async def ask(self, messages: list[Message], tools: list[Tool] | None = None, **how: object) -> Reply:
        """Every word that costs money goes through here."""
        async with self._limit_lock:
            if self.limit and self.run.spent >= self.limit:
                answer = await self.run.ask(
                    kind="limit",
                    text=f"This has cost ${self.run.spent:.2f}, which is the limit you set. Keep going?",
                    options=[{"name": "Keep going"}, {"name": "Stop here"}],
                )
                if answer.get("choice") != 0:
                    raise OverLimit
                self.limit = self.run.spent + max(self.limit, 1.0)
        reply = await self.llm.ask(self.model, messages, tools, **how)  # type: ignore[arg-type]
        await self.run.spend(reply.dollars)
        return reply

    # ── Drawing ───────────────────────────────────────────────────────────────

    async def paint(
        self,
        name: str,
        brief: str,
        *,
        device: str | None = None,
        over: Screen | None = None,
        take_of: str | None = None,
        note: str = "",
        title: str | None = None,
    ) -> tuple[Screen, Look | None]:
        """Draws one screen from a brief. `over` draws an existing one again."""
        async with self._room:
            device = device or (over.device if over else self.desk.device)
            await self.run.tell("drawing", screen=name, id=over.id if over else None, device=device, take_of=take_of)
            messages = [
                Message("system", painter_words(self.style, device)),
                Message("user", self._context(name, brief, device, over)),
            ]
            source = await self._stream(name, messages)
            screen, look, source = await self._put(
                name,
                source,
                device=device,
                note=note or "Drawn",
                ident=over.id if over else None,
                take_of=take_of,
            )
            await self.run.ink(name, None)
            await self.show(screen, note or ("Drawn again" if over else "Drawn"))
            screen, look = await self._repair(screen, look, source, messages)
            return screen, look

    async def _stream(self, name: str, messages: list[Message]) -> str:
        raw, last, shown = "", 0.0, ""

        async def heard(kind: str, words: str) -> None:
            nonlocal raw, last, shown
            if kind != "text":
                return
            raw += words
            if time.monotonic() - last > _BRIDGE_WAIT:
                last = time.monotonic()
                drawn = half_drawn(raw)
                if drawn != shown:
                    shown = drawn
                    await self.run.ink(name, drawn)

        reply = await self.ask(messages, most=20_000, heard=heard)
        whole = reply.text
        for _ in range(2):
            if reply.stopped != "length" or page.looks_finished(whole):
                break
            reply = await self.ask(
                [
                    *messages,
                    Message("assistant", whole),
                    Message(
                        "user", "You were cut off. Go on from exactly where you stopped, without repeating anything."
                    ),
                ],
                most=20_000,
                heard=heard,
            )
            whole += re.sub(r"^```\w*\n", "", reply.text)
        if len(re.sub(r"<[^>]+>|\s", "", page.body_of(whole))) < 20 and "<kit-" not in whole:
            raise ModelError(f"The model sent back an empty drawing for {name}.")
        return page.body_of(whole)

    async def _put(
        self,
        name: str,
        source: str,
        *,
        device: str | None = None,
        note: str = "",
        ident: str | None = None,
        take_of: str | None = None,
    ) -> tuple[Screen, Look | None, str]:
        """Finishes the kit pieces and photos, keeps the screen, and looks at it."""
        body, trouble = the_kit().expand(source)
        was = self.desk.screens.get(ident or "")
        others = {u for s in self.desk.screens.values() if s is not was for u in photos_in(s.code)}
        body = await self.photos.fill(body, was.code if was else "", others)
        screen = await self.desk.put(
            self.change,
            name,
            body,
            device=device,
            note=note,
            model=self.model.ident,
            ident=ident,
            take_of=take_of,
        )
        look = await self.look(screen)
        if trouble:
            screen.problems = [*trouble, *screen.problems]
        return screen, look, source

    async def look(self, screen: Screen, device: str | None = None) -> Look | None:
        seen = await eyes.look(screen.code, device or screen.device)
        if seen and (device is None or device == screen.device):
            await self.desk.seen(screen, seen)
        return seen

    async def show(self, screen: Screen, note: str) -> None:
        await self.run.tell(
            "screen",
            id=screen.id,
            screen=screen.name,
            note=note,
            shot=screen.shot,
            height=screen.height,
            device=screen.device,
            take_of=screen.take_of,
            problems=len(screen.problems),
        )

    # ── Repairing ─────────────────────────────────────────────────────────────

    async def _repair(
        self,
        screen: Screen,
        look: Look | None,
        source: str,
        messages: list[Message],
    ) -> tuple[Screen, Look | None]:
        """The painter sees its own work before anybody else is asked to judge it."""
        first, fixed = screen.shot, list[str]()
        for _ in range(2):
            wrong = serious(screen.problems)
            if look is None or not wrong:
                break
            await self.run.busy(f"Fixing {len(wrong)} thing{'s' * (len(wrong) > 1)} on {screen.name}")
            listed = "\n".join(f"- {p}" for p in wrong[:10])
            pictures = look.for_model()[:2] if self.model.sees else []
            try:
                reply = await self.ask(
                    [
                        messages[0],
                        messages[1],
                        Message("assistant", source),
                        Message("user", prompts.REPAIR.format(problems=listed), pictures),
                    ],
                    most=6000,
                )
            except ModelError as exc:
                logger.info("paint.repair_failed", screen=screen.name, error=str(exc))
                break
            if not has_blocks(reply.text):
                break
            better, _ = swap_blocks(source, reply.text)
            if better == source:
                break
            was = (screen.code, len(wrong), screen.shot, screen.height, screen.problems)
            screen, look, source = await self._put(screen.name, better, note="Fixed what looked wrong", ident=screen.id)
            if len(serious(screen.problems)) > was[1]:
                # It got worse. Keep what there was.
                screen = await self.desk.put(self.change, screen.name, was[0], ident=screen.id, note="Put back")
                screen.shot, screen.height, screen.problems = was[2:]
                break
            fixed += [p for p in wrong if p not in screen.problems]
        if fixed and screen.shot != first:
            await self.run.tell(
                "fixed",
                id=screen.id,
                screen=screen.name,
                before=first,
                after=screen.shot,
                height=screen.height,
                what=[plain(p) for p in fixed[:6]],
            )
        return screen, look

    # ── Editing ───────────────────────────────────────────────────────────────

    def source(self, screen: Screen) -> str:
        return collapse(page.body_text(screen.code))

    async def rewrite(self, screen: Screen, source: str, note: str) -> tuple[Screen, Look | None]:
        before = screen.shot
        screen, look, _ = await self._put(screen.name, source, note=note, ident=screen.id)
        await self.run.tell(
            "edited",
            id=screen.id,
            screen=screen.name,
            note=note,
            before=before,
            after=screen.shot,
            height=screen.height,
        )
        return screen, look

    # ── What a painter is told ────────────────────────────────────────────────

    def _context(self, name: str, brief: str, device: str, over: Screen | None) -> str:
        desk = self.desk
        width, height = page.DEVICES[device]
        lines = [f"The product: {desk.name}", f"This screen: {name}, for a {device} ({width}×{height})"]
        lines.append("The design (already in the page, as the class names you know):\n" + design_words(desk))
        others = [f"{s.name}: {page.outline(s.code)[:260]}" for s in desk.chosen if s.name.lower() != name.lower()]
        names = [s.name for s in desk.chosen] + list(self.run.drawing)
        lines.append("Every screen, for data-goto: " + ", ".join(dict.fromkeys([*self.planned, *names, name])))
        if others:
            lines.append("What the others show, so names and numbers agree:\n" + "\n".join(others))
        for part, code in desk.parts.items():
            lines.append(
                f"Shared part, put in with <!--part:{part}--> and not to be written again:\n{collapse(code)[:900]}"
            )
        if self.rules:
            lines.append("House rules, always:\n" + "\n".join(f"- {r}" for r in self.rules))
        if over:
            lines.append("The screen as it is now, to be drawn again:\n" + self.source(over)[:14_000])
        lines.append("The brief:\n" + brief)
        return "\n\n".join(lines)


def painter_words(style: str, device: str) -> str:
    kit = the_kit()
    pieces = prompts.KIT.replace("{patterns}", "|".join(drawn.PATTERNS)).replace("{art}", "|".join(kit.art))
    return "\n\n".join(
        [
            prompts.PAINTER.format(style=prompts.PAINTER_FREE if style == "free" else prompts.PAINTER_KIT),
            prompts.TASTE,
            prompts.WORDS,
            prompts.PAPER,
            pieces.replace("{blocks}", kit.catalogue(device)),
        ]
    )


def design_words(desk: Desk) -> str:
    d = desk.design
    colors = ", ".join(f"{k} {v}" for k, v in d.colors.items())
    return (
        f"{d.name}: {d.idea}\n{colors}\nHeadlines in {d.fonts.headline} {d.weight}, text in {d.fonts.body}. "
        f"Corners {d.radius}, {d.buttons} buttons, {d.shadow} shadows, {d.line} lines, {d.space} spacing."
        + (f"\n{d.notes}" if d.notes else "")
    )


def half_drawn(raw: str) -> str:
    """As much of an unfinished drawing as can be shown: whole tags, whole kit pieces."""
    text = re.sub(r"\A.*?(?=<body\b)", "", raw, flags=re.DOTALL) if "<body" in raw else raw
    text = re.sub(r"\A```\w*\s*", "", text)
    text = _KIT_OPEN.sub("", text)
    text = re.sub(r"<[^<>]*\Z", "", text)
    # A script in progress would show as text.
    text = re.sub(r"<(script|style|svg)\b(?:(?!</\1\s*>).)*\Z", "", text, flags=re.DOTALL)
    return the_kit().expand(text)[0]


def serious(problems: list[str]) -> list[str]:
    return [p for p in problems if not (p.startswith("[") and p[1:].split("]")[0] in _MINOR)]


def plain(problem: str) -> str:
    """A measured problem, for a person."""
    text = re.sub(r"^\[\w+\] ", "", problem)
    where = re.search(r"\"([^\"]{2,60})\"", text.split(" At <", 1)[1]) if " At <" in text else None
    text = re.sub(r" on top of <[^>]*>.*$", " on top of something else", text.split(" At <", 1)[0])
    return f"{text.rstrip('.')}" + (f": “{where.group(1)}”" if where else "")
