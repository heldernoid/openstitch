"""Puts a run together: the right model, everything it should know, and who does the work."""

from __future__ import annotations

import re
from pathlib import Path

import aiosqlite
import structlog

from ..config import config
from ..db.repositories.settings import SettingsRepository
from ..db.repositories.skills import SkillsRepository, filled
from . import directions, page
from .brands import read_design
from .catalogue import Entry, as_model, catalogue, pick
from .desk import Desk, Desks
from .director import Director, as_state
from .eyes import eyes
from .guided import Guided, fitting
from .kit import the_kit
from .llm import LLM, Model, ModelError, llm
from .paint import Hands, OverLimit
from .photos import the_photos
from .runs import Asked, Run, Runs
from .servers import servers_of

logger: structlog.BoundLogger = structlog.get_logger()


async def keys_of(conn: aiosqlite.Connection) -> dict[str, str]:
    """Keys by provider. What was set in the app wins over the environment."""
    stored = await SettingsRepository(conn).get_api_keys()
    env = {
        "openai": config.openai_api_key,
        "anthropic": config.anthropic_api_key,
        "gemini": config.gemini_api_key,
        "openrouter": config.openrouter_api_key,
    }
    return {p: stored.get(f"{p}_api_key") or k for p, k in env.items() if stored.get(f"{p}_api_key") or k}


class Studio:
    def __init__(self, conn: aiosqlite.Connection, folder: Path, voice: LLM = llm) -> None:
        self.conn, self.folder, self.llm = conn, folder, voice
        self.desks = Desks(conn, folder)
        self.runs = Runs(conn)
        self.photos = the_photos(folder / "photos.json")

    async def close(self) -> None:
        await self.runs.stop_all()
        await eyes.close()

    async def model_for(self, wanted: str) -> tuple[Entry, Model]:
        keys, servers = await keys_of(self.conn), await servers_of(self.conn)
        settings = await SettingsRepository(self.conn).get_all()
        wanted = wanted or settings.get("model", "")
        entries = await catalogue.all(keys, servers)
        entry = pick(entries, wanted)
        if entry is None and entries:
            server = next((s for s in servers if s.id == Model(wanted).provider), None)
            where = f"{server.name} isn't answering at {server.url}, or it" if server else "The server that had it"
            raise ModelError(
                f"The model you chose isn't there. {where} no longer has it. Start it again, or choose another model."
            )
        if entry is None:
            raise ModelError("There's no model to work with yet. Add a key in Settings, or a server of your own.")
        return entry, as_model(entry, keys, servers)

    async def start(self, desk: Desk, asked: Asked) -> Run:
        return await self.runs.start(desk, asked, lambda run: self._work(run, desk, asked))

    async def _work(self, run: Run, desk: Desk, asked: Asked) -> None:
        entry, model = await self.model_for(asked.model)
        asked.model = entry.id
        await self.conn.execute("UPDATE runs SET model = ? WHERE id = ?", (entry.id, run.id))
        await run.tell("model", id=entry.id, name=entry.name)
        settings = await SettingsRepository(self.conn).get_all()
        way = settings.get("agent_way", "auto")
        guided = way == "guided" or (way == "auto" and entry.small)
        if asked.device in page.DEVICES and not desk.chosen:
            await desk.use_device(asked.device)
        what = asked.prompt.strip().splitlines()[0][:120] if asked.prompt.strip() else "A request"
        async with desk.change("agent", what, run.id) as change:
            h = Hands(
                run,
                desk,
                self.llm,
                model,
                self.photos,
                change,
                limit=_dollars(settings.get("spend_limit"), 2.0),
                rules=await self._rules(desk.id),
                at_once=1 if entry.local else 4,
            )
            try:
                await self._go(h, asked, guided)
            except OverLimit:
                await run.tell(
                    "done", text="Stopped at your limit. What was drawn so far is on the canvas.", guesses=[], next=[]
                )
        if desk.name in ("New Project", "Untitled", ""):
            await desk.call_it(None, " ".join(re.sub(r"[^\w\s'-]", "", what).split()[:4]).title() or "Untitled")

    async def _go(self, h: Hands, asked: Asked, guided: bool) -> None:
        desk, pictures = h.desk, [p for p in map(self._file, asked.pictures) if p]
        fresh = not desk.chosen
        opening, chosen = asked.prompt.strip(), False
        brand = self._brand(asked.look.removeprefix("brand:")) if asked.look.startswith("brand:") else ""
        if asked.look and not brand:
            await Director(h, {}, {}).apply_design({"look": asked.look})
            chosen = True
        if fresh and asked.directions and not chosen and not brand:
            looks = the_kit().looks if h.model.window > 40_000 and not guided else fitting(the_kit().looks, opening, 10)
            said = await directions.choose(h, opening, pictures if h.model.sees else [], looks)
            chosen = desk.has_design
            opening += f"\n\n{said}"
        if guided:
            await Guided(h).work(opening, chosen)
            return

        lines = [as_state(desk)]
        before = await self.runs.before(desk.id) if desk.chosen else []
        if before:
            lines.append(
                "Earlier in this project:\n"
                + "\n".join(f"- They asked: {p[:300]}\n  You: {s[:400]}" for p, s in before)
            )
        if h.rules:
            lines.append("House rules, always:\n" + "\n".join(f"- {r}" for r in h.rules))
        if brand:
            lines.append(
                f"They chose the brand design system “{asked.look.removeprefix('brand:')}”. Take its colours, type, shapes and "
                "manner for set_design, and put the rest of what makes it recognisable in notes. If a font isn't on Google "
                "Fonts, take the nearest that is. Use the style, not the brand's name or logo:\n" + brand[:9000]
            )
        elif chosen and asked.look:
            lines.append(f"They chose the look “{desk.design.name}”, which is set already. Keep to it.")
        if desk.notes and not desk.has_design:
            lines.append(
                "This project was made with an earlier version. Its design was described like this. Turn it into "
                "set_design before anything else:\n" + desk.notes[:6000]
            )
        if asked.screen and desk.find(asked.screen):
            lines.append(f"They have the screen “{asked.screen}” selected, so that's probably what they mean.")
        if asked.pointed:
            lines.append(
                f"They pointed at this on “{asked.pointed.get('screen', '')}”, and mean only this:\n"
                f"{str(asked.pointed.get('html', ''))[:1500]}"
            )
        if pictures:
            lines.append(
                "They attached the pictures below. If they ask you to copy one, keep to its layout, content and colours "
                "closely. Otherwise take from it what they say, or its feeling."
                if h.model.sees
                else "They attached a picture, but this model can't see pictures. Say so when you finish."
            )
        lines.append("What they ask now:\n" + opening)
        guides, about = await self._guides()
        await Director(h, guides, about).work("\n\n".join(lines), pictures)

    def _file(self, name: str) -> bytes | None:
        if not re.fullmatch(r"[\w-]+\.(jpg|jpeg|png)", name):
            return None
        path = self.folder / "files" / name
        return path.read_bytes() if path.exists() else None

    @staticmethod
    def _brand(name: str) -> str:
        try:
            return read_design(name)
        except FileNotFoundError:
            return ""

    async def _rules(self, project_id: str) -> list[str]:
        async with self.conn.execute(
            "SELECT text FROM rules WHERE project_id IS NULL OR project_id = ? ORDER BY created_at", (project_id,)
        ) as cur:
            return [r["text"] async for r in cur]

    async def _guides(self) -> tuple[dict[str, str], dict[str, str]]:
        words, about = {}, {}
        for skill in await SkillsRepository(self.conn).list_global():
            if not skill.is_active:
                continue
            words[skill.name] = filled(skill)
            about[skill.name] = skill.description
        return words, about


def _dollars(text: str | None, default: float) -> float:
    try:
        return max(0.0, float(text)) if text not in (None, "") else default  # type: ignore[arg-type]
    except ValueError:
        return default
