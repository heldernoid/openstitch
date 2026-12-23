"""The desk: one project's design, shared parts and screens.

Everything that changes a project goes through here, whether the agent or a person does it.
So both can do the same things, every change can be undone, and every version says whose it is.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import uuid
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import aiosqlite

from . import page
from .design import Design, readable
from .eyes import Look

Author = Literal["you", "agent"]
Json = dict[str, Any]


_HOMES = {"home", "start", "today", "overview", "welcome", "início", "inicio", "startseite", "accueil"}


def now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class Screen:
    id: str
    project_id: str
    name: str
    device: str = "desktop"
    code: str = ""
    framework: str = "html_tailwind"
    height: int = 0
    shot: str = ""
    problems: list[str] = field(default_factory=list)
    x: float | None = None
    y: float | None = None
    take_of: str | None = None
    created_at: str = ""
    updated_at: str = ""

    @property
    def ours(self) -> bool:
        """Older React and Vue screens can be shown, but not taken apart and put together."""
        return self.framework == "html_tailwind"


_COLUMNS = (
    "id",
    "project_id",
    "name",
    "device",
    "code",
    "framework",
    "height",
    "shot",
    "x",
    "y",
    "take_of",
    "created_at",
    "updated_at",
)


def _screen(row: aiosqlite.Row) -> Screen:
    values = {c: row[c] for c in _COLUMNS}
    return Screen(**values, problems=json.loads(row["problems_json"] or "[]"))


@dataclass
class Change:
    """What each thing looked like before somebody touched it."""

    author: Author
    what: str
    run_id: str | None = None
    before: dict[str, Any] = field(default_factory=dict)


class Desk:
    def __init__(self, conn: aiosqlite.Connection, folder: Path, project_id: str) -> None:
        self.conn = conn
        self.folder = folder
        self.id = project_id
        self.name = ""
        self.device = "desktop"
        self.design = Design()
        self.has_design = False
        self.notes = ""  # an older project's DESIGN.md, or the brand somebody picked
        self.parts: dict[str, str] = {}
        self.screens: dict[str, Screen] = {}
        self.spent = 0.0
        self.lock = asyncio.Lock()

    async def load(self) -> Desk | None:
        async with self.conn.execute("SELECT * FROM projects WHERE id = ?", (self.id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        self.name, self.device, self.spent = row["name"], row["device"], row["spent"]
        self.notes = row["design_md"] or ""
        self.has_design = bool(row["design_json"])
        self.design = Design.model_validate_json(row["design_json"]) if self.has_design else Design()
        self.parts = json.loads(row["parts_json"] or "{}")
        async with self.conn.execute(
            "SELECT * FROM screens WHERE project_id = ? ORDER BY created_at, rowid", (self.id,)
        ) as cur:
            self.screens = {r["id"]: _screen(r) async for r in cur}
        return self

    # ── Finding things ────────────────────────────────────────────────────────

    @property
    def chosen(self) -> list[Screen]:
        """The screens, without other takes of them that haven't been chosen."""
        return [s for s in self.screens.values() if not s.take_of]

    @property
    def first(self) -> Screen | None:
        """Where the app starts: a home, or what was drawn first."""
        screens = [s for s in self.chosen if s.ours]
        return next((s for s in screens if s.name.lower() in _HOMES), screens[0] if screens else None)

    @property
    def old_head(self) -> str:
        """Projects from before the agent keep the look their screens came with, until they get a design."""
        if self.has_design:
            return ""
        return next((h for s in self.screens.values() if s.ours and (h := page.old_head(s.code, self.design))), "")

    def find(self, name: str) -> Screen | None:
        wanted = name.strip().lower()
        if wanted in self.screens:
            return self.screens[wanted]
        names = {s.name.lower(): s for s in self.screens.values()}
        if wanted in names:
            return names[wanted]
        near = difflib.get_close_matches(wanted, names, 1, 0.75)
        return names[near[0]] if near else None

    def links(self, screen: Screen) -> list[Json]:
        names = {s.name.lower(): s.id for s in self.chosen}
        return [{"name": n, "to": names.get(n.lower())} for n in page.gotos(screen.code)]

    def dead_links(self, extra: list[str] | None = None) -> dict[str, list[str]]:
        """Links to screens that don't exist, and which screens have them."""
        names = {s.name.lower() for s in self.chosen} | {n.lower() for n in extra or []}
        out: dict[str, list[str]] = {}
        for s in self.chosen:
            for target in page.gotos(s.code):
                if target.lower() not in names:
                    out.setdefault(target, []).append(s.name)
        return out

    def as_json(self, screen: Screen) -> Json:
        out = asdict(screen)
        out["links"] = self.links(screen)
        return out

    def describe(self) -> Json:
        return {
            "id": self.id,
            "name": self.name,
            "device": self.device,
            "design": self.design.model_dump() if self.has_design else None,
            "vars": page.design_vars(self.design),
            "head": self.old_head or page.head_of(self.design, self.name),
            "first": self.first.name if self.first else None,
            "parts": self.parts,
            "spent": self.spent,
            "screens": [self.as_json(s) for s in self.screens.values()],
        }

    # ── Changing things ───────────────────────────────────────────────────────

    @asynccontextmanager
    async def change(self, author: Author, what: str, run_id: str | None = None) -> AsyncIterator[Change]:
        """Keeps what was there before. One entry in the history however much happens inside."""
        change = Change(author, what, run_id)
        try:
            yield change
        finally:
            await self._remember(change)

    async def _remember(self, change: Change) -> None:
        after = {key: self._state(key) for key in change.before}
        before = {k: v for k, v in change.before.items() if v != after[k]}
        if not before:
            return
        # A new change ends the line of things that could have been done again.
        await self.conn.execute("DELETE FROM changes WHERE project_id = ? AND undone = 1", (self.id,))
        await self.conn.execute(
            "INSERT INTO changes (project_id, run_id, author, what, before_json, after_json, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                self.id,
                change.run_id,
                change.author,
                change.what,
                json.dumps(before),
                json.dumps({k: after[k] for k in before}),
                now(),
            ),
        )
        await self.conn.commit()

    def _state(self, key: str) -> Any:
        kind, _, ident = key.partition(":")
        if kind == "screen":
            screen = self.screens.get(ident)
            return asdict(screen) if screen else None
        if key == "design":
            return self.design.model_dump() if self.has_design else None
        return {"parts": self.parts, "name": self.name, "device": self.device}[key]

    def _touch(self, change: Change, *keys: str) -> None:
        for key in keys:
            if key not in change.before:
                change.before[key] = json.loads(json.dumps(self._state(key)))

    async def _write_screen(self, s: Screen) -> None:
        values = asdict(s)
        columns = [*_COLUMNS, "problems_json"]
        values["problems_json"] = json.dumps(s.problems)
        await self.conn.execute(
            f"INSERT INTO screens ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})"
            f" ON CONFLICT(id) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in columns[2:])}",
            [values[c] for c in columns],
        )

    async def _write_project(self) -> None:
        await self.conn.execute(
            "UPDATE projects SET name = ?, device = ?, design_json = ?, parts_json = ?, spent = ?, updated_at = ?"
            " WHERE id = ?",
            (
                self.name,
                self.device,
                self.design.model_dump_json() if self.has_design else None,
                json.dumps(self.parts),
                self.spent,
                now(),
                self.id,
            ),
        )

    async def put(
        self,
        change: Change,
        name: str,
        raw: str,
        *,
        device: str | None = None,
        note: str = "",
        model: str = "",
        ident: str | None = None,
        take_of: str | None = None,
    ) -> Screen:
        """Draws a screen, or draws over one. `raw` is a body, or a whole page in any wrapping."""
        async with self.lock:
            screen = self.screens.get(ident) if ident else (None if take_of else self.find_exact(name))
            fresh = screen is None
            if screen is None:
                screen = Screen(uuid.uuid4().hex, self.id, name.strip()[:60], device or self.device, created_at=now())
                screen.take_of = take_of
            self._touch(change, f"screen:{screen.id}")
            self.screens[screen.id] = screen
            if device:
                screen.device = device
            screen.framework = "html_tailwind"
            screen.code = page.assemble(raw, self.design, self.parts, screen.name, self.old_head)
            screen.updated_at = now()
            await self._write_screen(screen)
            await self._version(screen, change.author, note or ("Drawn" if fresh else "Changed"), model)
            await self._write_project()
            await self.conn.commit()
            return screen

    def find_exact(self, name: str) -> Screen | None:
        return next((s for s in self.chosen if s.name.lower() == name.strip().lower()), None)

    async def _version(self, screen: Screen, author: Author, note: str, model: str = "") -> None:
        await self.conn.execute(
            "INSERT INTO screen_versions (id, screen_id, code, prompt, model, created_at, author)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, screen.id, screen.code, note[:300], model, now(), author),
        )

    async def seen(self, screen: Screen, look: Look) -> None:
        """Keeps the picture. A picture isn't a change, so there's nothing to undo."""
        shots = self.folder / "shots"
        shots.mkdir(parents=True, exist_ok=True)
        name = f"{screen.id}-{zlib.crc32(look.picture):08x}.jpg"
        await asyncio.to_thread((shots / name).write_bytes, look.picture)
        screen.shot, screen.height = name, look.height
        screen.problems = [p.line() for p in look.problems]
        await self._write_screen(screen)
        await self.conn.commit()

    async def restyle(self, change: Change, design: Design) -> list[str]:
        """A new design on every screen at once. No drawing involved."""
        async with self.lock:
            design, moved = readable(design)
            self._touch(change, "design", *(f"screen:{s.id}" for s in self.screens.values() if s.ours))
            self.design, self.has_design = design, True
            await self._reassemble()
            await self._write_project()
            await self.conn.commit()
            return moved

    async def set_part(self, change: Change, name: str, code: str) -> list[Screen]:
        """A shared header or footer. Returns the screens that have it."""
        async with self.lock:
            using = [s for s in self.screens.values() if s.ours and name in page.parts_used(s.code)]
            self._touch(change, "parts", *(f"screen:{s.id}" for s in using))
            self.parts = {**self.parts, name: code.strip()}
            await self._reassemble(using)
            await self._write_project()
            await self.conn.commit()
            return using

    async def _reassemble(self, which: list[Screen] | None = None) -> None:
        for s in which if which is not None else self.screens.values():
            if s.ours and s.code:
                s.code = page.assemble(s.code, self.design, self.parts, s.name, self.old_head)
                s.updated_at = now()
                await self._write_screen(s)

    async def rename(self, change: Change, screen: Screen, name: str) -> None:
        async with self.lock:
            old, new = screen.name, name.strip()[:60]
            taken = self.find_exact(new)
            if not new or (taken and taken is not screen):
                raise ValueError(f"There's already a screen called {new!r}" if new else "A screen needs a name")
            self._touch(change, "parts", *(f"screen:{s.id}" for s in self.screens.values()))
            screen.name = new
            self.parts = {k: page.rename_goto(v, old, new) for k, v in self.parts.items()}
            for s in self.screens.values():
                if s.ours:
                    s.code = page.rename_goto(s.code, old, new)
            await self._reassemble()
            await self._write_screen(screen)
            await self._write_project()
            await self.conn.commit()

    async def remove(self, change: Change, screen: Screen) -> None:
        async with self.lock:
            gone = [screen, *(s for s in self.screens.values() if s.take_of == screen.id)]
            for s in gone:
                self._touch(change, f"screen:{s.id}")
                self.screens.pop(s.id, None)
                await self.conn.execute("DELETE FROM screens WHERE id = ?", (s.id,))
            await self.conn.commit()

    async def keep_take(self, change: Change, take: Screen) -> Screen:
        """Puts one take in the original's place and clears the others away."""
        original = self.screens.get(take.take_of or "")
        if original is None:
            raise ValueError("That isn't another take of a screen")
        kept = await self.put(change, original.name, take.code, ident=original.id, note=f"Kept “{take.name}”")
        for other in [s for s in self.screens.values() if s.take_of == original.id]:
            self._touch(change, f"screen:{other.id}")
            self.screens.pop(other.id)
            await self.conn.execute("DELETE FROM screens WHERE id = ?", (other.id,))
        kept.shot, kept.height, kept.problems = take.shot, take.height, take.problems
        await self._write_screen(kept)
        await self.conn.commit()
        return kept

    async def in_order(self, names: list[str]) -> None:
        """Screens drawn side by side finish in any order. They belong in the order they were planned in."""
        async with self.lock:
            screens = [s for n in names if (s := self.find_exact(n))]
            for s, at in zip(screens, sorted(s.created_at for s in screens), strict=True):
                s.created_at = at
                await self._write_screen(s)
            self.screens = {s.id: s for s in sorted(self.screens.values(), key=lambda s: s.created_at)}
            await self.conn.commit()

    async def place(self, spots: dict[str, tuple[float, float]]) -> None:
        for ident, (x, y) in spots.items():
            if ident in self.screens:
                self.screens[ident].x, self.screens[ident].y = x, y
                await self._write_screen(self.screens[ident])
        await self.conn.commit()

    async def call_it(self, change: Change | None, name: str) -> None:
        if change:
            self._touch(change, "name")
        self.name = name.strip()[:60] or self.name
        await self._write_project()
        await self.conn.commit()

    async def use_device(self, device: str) -> None:
        if device in page.DEVICES:
            self.device = device
            await self._write_project()
            await self.conn.commit()

    async def spend(self, dollars: float) -> None:
        self.spent += dollars
        await self.conn.execute("UPDATE projects SET spent = ? WHERE id = ?", (self.spent, self.id))
        await self.conn.commit()

    # ── Going back ────────────────────────────────────────────────────────────

    async def undo(self, redo: bool = False) -> Json | None:
        """Takes back the last change, whoever made it, or makes it again. None when there isn't one."""
        order = "undone = 1 ORDER BY id" if redo else "undone = 0 ORDER BY id DESC"
        async with self.conn.execute(
            f"SELECT * FROM changes WHERE project_id = ? AND {order} LIMIT 1", (self.id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        async with self.lock:
            await self._restore(json.loads(row["after_json" if redo else "before_json"]))
            await self.conn.execute("UPDATE changes SET undone = ? WHERE id = ?", (0 if redo else 1, row["id"]))
            await self.conn.commit()
        return {"what": row["what"], "author": row["author"], "run_id": row["run_id"]}

    async def _restore(self, states: Json) -> None:
        for key, state in states.items():
            kind, _, ident = key.partition(":")
            if kind == "screen" and state is None:
                self.screens.pop(ident, None)
                await self.conn.execute("DELETE FROM screens WHERE id = ?", (ident,))
            elif kind == "screen":
                old = self.screens.get(ident)
                back = Screen(**state)
                if old:  # where it lies on the canvas isn't part of the drawing
                    back.x, back.y = old.x, old.y
                self.screens[ident] = back
                await self._write_screen(back)
            elif key == "design":
                self.has_design = state is not None
                self.design = Design.model_validate(state) if state else Design()
            else:
                setattr(self, key, state)
        self.screens = dict(sorted(self.screens.items(), key=lambda kv: kv[1].created_at))
        await self._write_project()

    async def history(self) -> Json:
        async with self.conn.execute(
            "SELECT id, author, what, undone, run_id, created_at FROM changes WHERE project_id = ?"
            " ORDER BY id DESC LIMIT 60",
            (self.id,),
        ) as cur:
            rows = [dict(r) async for r in cur]
        return {
            "changes": rows,
            "undo": next((r["what"] for r in rows if not r["undone"]), None),
            "redo": next((r["what"] for r in reversed(rows) if r["undone"]), None),
        }

    async def versions(self, screen: Screen) -> list[Json]:
        async with self.conn.execute(
            "SELECT id, prompt AS note, author, model, created_at FROM screen_versions WHERE screen_id = ?"
            " ORDER BY created_at DESC, rowid DESC",
            (screen.id,),
        ) as cur:
            return [dict(r) async for r in cur]

    async def bring_back(self, change: Change, screen: Screen, version_id: str) -> Screen:
        async with self.conn.execute(
            "SELECT code FROM screen_versions WHERE id = ? AND screen_id = ?", (version_id, screen.id)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            raise ValueError("That version isn't here any more")
        return await self.put(change, screen.name, row["code"], ident=screen.id, note="Went back to an earlier version")


class Desks:
    """One desk per project, so the agent and the person at the screen see the same one."""

    def __init__(self, conn: aiosqlite.Connection, folder: Path) -> None:
        self.conn, self.folder = conn, folder
        self._open: dict[str, Desk] = {}
        self._lock = asyncio.Lock()

    async def get(self, project_id: str) -> Desk | None:
        async with self._lock:
            if project_id not in self._open:
                desk = await Desk(self.conn, self.folder, project_id).load()
                if desk is None:
                    return None
                self._open[project_id] = desk
            return self._open[project_id]

    def close(self, project_id: str) -> None:
        self._open.pop(project_id, None)
