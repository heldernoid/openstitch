"""Runs: requests to the agent. They go on whether or not anybody is watching.

Everything that happens is written down in order, so a page can be closed and opened again, and
several windows can watch the same run.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import aiosqlite
import structlog

from .desk import Desk, now
from .llm import ModelError

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]
_OVER = {"finished", "failed", "stopped", "interrupted"}


@dataclass
class Asked:
    """What somebody asked for, and what they pointed at or attached."""

    prompt: str
    model: str = ""
    device: str = ""
    look: str = ""  # a look from the kit, or "brand:name"
    screen: str = ""  # the screen that was selected
    pointed: Json | None = None  # {screen, html, text}
    pictures: list[str] = field(default_factory=list)  # names in the files folder
    directions: bool = False  # show three directions first


class Run:
    def __init__(self, conn: aiosqlite.Connection, desk: Desk, asked: Asked, ident: str | None = None) -> None:
        self.id = ident or uuid.uuid4().hex
        self.conn, self.desk, self.asked = conn, desk, asked
        self.state = "running"
        self.spent = 0.0
        self.said: list[str] = []  # what somebody added while it was running
        self.drawing: dict[str, str] = {}  # what's on the paper right now, by screen name
        self.doing = ""  # what the agent is busy with this second
        self.task: asyncio.Task[None] | None = None
        self._events: list[Json] = []
        self._more = asyncio.Condition()
        self._answer: asyncio.Future[Json] | None = None

    # ── Telling ───────────────────────────────────────────────────────────────

    async def tell(self, kind: str, /, **data: Any) -> None:
        """Something worth keeping."""
        event = {"seq": len(self._events) + 1, "type": kind, "at": now(), **data}
        self._events.append(event)
        await self.conn.execute(
            "INSERT INTO run_events (run_id, seq, event_json) VALUES (?, ?, ?)",
            (self.id, event["seq"], json.dumps(event, ensure_ascii=False)),
        )
        await self.conn.commit()
        async with self._more:
            self._more.notify_all()

    async def ink(self, screen: str, code: str | None) -> None:
        """A drawing in progress. Only the newest state matters, so it isn't kept."""
        if code is None:
            self.drawing.pop(screen, None)
        else:
            self.drawing[screen] = code
        async with self._more:
            self._more.notify_all()

    async def busy(self, words: str) -> None:
        self.doing = words
        async with self._more:
            self._more.notify_all()

    async def watch(self, after: int = 0) -> AsyncIterator[Json]:
        """Everything from `after` on, then whatever comes, until the run is over."""
        sent: dict[str, int] = {}
        doing = ""
        while True:
            if self.doing != doing:
                doing = self.doing
                yield {"type": "doing", "text": doing}
            for event in self._events[after:]:
                after = event["seq"]
                yield event
            for screen, code in list(self.drawing.items()):
                was = sent.get(screen, 0)
                if len(code) == was:
                    continue
                # Drawings only grow. When one got shorter, it was started again.
                start = was if len(code) > was else 0
                sent[screen] = len(code)
                yield {"type": "ink", "screen": screen, "from": start, "code": code[start:]}
            for gone in [s for s in sent if s not in self.drawing]:
                del sent[gone]
            if self.state in _OVER and after >= len(self._events):
                return
            async with self._more:
                nothing = after >= len(self._events) and self.doing == doing
                if nothing and all(len(c) == sent.get(s, 0) for s, c in self.drawing.items()):
                    if self.state in _OVER:
                        return
                    await self._more.wait()

    async def spend(self, dollars: float) -> None:
        self.spent += dollars
        await self.desk.spend(dollars)

    # ── Listening ─────────────────────────────────────────────────────────────

    async def ask(self, **question: Any) -> Json:
        """Stops until somebody answers: {"choice": 0} or {"text": "…"}."""
        self._answer = asyncio.get_running_loop().create_future()
        await self._become("asking")
        await self.tell("question", **question)
        try:
            answer = await self._answer
        finally:
            self._answer = None
        await self._become("running")
        await self.tell("answered", **answer)
        return answer

    async def say(self, text: str, choice: int | None = None) -> None:
        """Somebody answered, or added something while the agent is busy."""
        if self._answer and not self._answer.done():
            self._answer.set_result({"text": text, "choice": choice})
            return
        if text.strip():
            self.said.append(text.strip())
            await self.tell("steer", text=text.strip())

    def heard(self) -> list[str]:
        said, self.said = self.said, []
        return said

    # ── Living ────────────────────────────────────────────────────────────────

    async def _become(self, state: str) -> None:
        self.state = state
        await self.conn.execute(
            "UPDATE runs SET state = ?, spent = ?, ended_at = ? WHERE id = ?",
            (state, self.spent, now() if state in _OVER else None, self.id),
        )
        await self.conn.commit()

    async def summarise(self, words: str) -> None:
        await self.conn.execute("UPDATE runs SET summary = ? WHERE id = ?", (words[:2000], self.id))

    async def live(self, work: Callable[[Run], Awaitable[None]]) -> None:
        async def over(state: str, **data: Any) -> None:
            self.drawing.clear()
            # Watchers leave once it's over, so the last words come first.
            await self.tell(state, spent=self.spent, **data)
            await self._become(state)
            async with self._more:
                self._more.notify_all()

        try:
            await work(self)
            await over("finished")
        except asyncio.CancelledError:
            await asyncio.shield(over("stopped"))
        except ModelError as exc:
            await over("failed", text=str(exc))
        except Exception as exc:
            logger.exception("run.failed", run=self.id)
            await over("failed", text=f"Something went wrong here: {type(exc).__name__}. The log has more.")


class Runs:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self.conn = conn
        self._live: dict[str, Run] = {}

    async def recover(self) -> None:
        """What was going on when the server went down isn't any more."""
        await self.conn.execute(
            "UPDATE runs SET state = 'interrupted', ended_at = ? WHERE state IN ('running', 'asking')", (now(),)
        )
        await self.conn.commit()

    def live(self, project_id: str) -> Run | None:
        return next((r for r in self._live.values() if r.desk.id == project_id and r.state not in _OVER), None)

    def get(self, run_id: str) -> Run | None:
        return self._live.get(run_id)

    async def start(self, desk: Desk, asked: Asked, work: Callable[[Run], Awaitable[None]]) -> Run:
        run = Run(self.conn, desk, asked)
        await self.conn.execute(
            "INSERT INTO runs (id, project_id, prompt, asked_json, model, started_at) VALUES (?, ?, ?, ?, ?, ?)",
            (run.id, desk.id, asked.prompt, json.dumps(asked.__dict__), asked.model, now()),
        )
        await self.conn.commit()
        self._live[run.id] = run
        run.task = asyncio.create_task(run.live(work))
        # Keep the last few in memory, for windows that are still catching up.
        for old in [r for r in self._live.values() if r.state in _OVER][:-10]:
            del self._live[old.id]
        return run

    async def stop(self, run_id: str) -> None:
        run = self._live.get(run_id)
        if run and run.task and not run.task.done():
            run.task.cancel()
            await asyncio.wait([run.task], timeout=5)

    async def stop_all(self) -> None:
        await asyncio.gather(*(self.stop(r) for r in list(self._live)))

    async def of_project(self, project_id: str) -> list[Json]:
        async with self.conn.execute(
            "SELECT id, prompt, asked_json, state, model, summary, spent, started_at, ended_at FROM runs"
            " WHERE project_id = ? ORDER BY started_at",
            (project_id,),
        ) as cur:
            runs = [dict(r) async for r in cur]
        for run in runs:
            run["asked"] = json.loads(run.pop("asked_json"))
            run["events"] = await self.events(run["id"])
        return runs

    async def events(self, run_id: str, after: int = 0) -> list[Json]:
        async with self.conn.execute(
            "SELECT event_json FROM run_events WHERE run_id = ? AND seq > ? ORDER BY seq", (run_id, after)
        ) as cur:
            return [json.loads(r[0]) async for r in cur]

    async def before(self, project_id: str, most: int = 6) -> list[tuple[str, str]]:
        """The last few exchanges, so the agent knows what was said."""
        async with self.conn.execute(
            "SELECT prompt, summary, state FROM runs WHERE project_id = ? AND state IN"
            " ('finished', 'stopped', 'failed', 'interrupted') ORDER BY started_at DESC LIMIT ?",
            (project_id, most),
        ) as cur:
            rows = [r async for r in cur]
        return [(r["prompt"], r["summary"] or f"({r['state']})") for r in reversed(rows)]
