"""Asking the agent for something, watching it work, and steering it."""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from ..agent.catalogue import as_json, catalogue, pick
from ..agent.desk import now
from ..agent.eyes import eyes
from ..agent.runs import Asked
from ..agent.servers import servers_of
from ..agent.studio import keys_of
from ..db.repositories.settings import SettingsRepository
from ..origins import may_connect
from .projects import ADesk, AStudio

logger: structlog.BoundLogger = structlog.get_logger()

router = APIRouter()

Json = dict[str, Any]


class Request(BaseModel):
    prompt: str = Field(min_length=1, max_length=20_000)
    model: str = ""
    device: str = ""
    look: str = ""
    screen: str = ""
    pointed: Json | None = None
    pictures: list[str] = Field(default_factory=list, max_length=4)
    directions: bool = False


class Said(BaseModel):
    text: str = ""
    choice: int | None = None


@router.post("/api/projects/{project_id}/runs", status_code=201)
async def start_run(body: Request, desk: ADesk, studio: AStudio) -> Json:
    if studio.runs.live(desk.id):
        raise HTTPException(409, "The agent is already working on this project.")
    run = await studio.start(desk, Asked(**body.model_dump()))
    return {"id": run.id}


@router.get("/api/projects/{project_id}/runs")
async def list_runs(desk: ADesk, studio: AStudio) -> list[Json]:
    return await studio.runs.of_project(desk.id)


@router.post("/api/runs/{run_id}/say", status_code=204)
async def say(run_id: str, body: Said, studio: AStudio) -> None:
    run = studio.runs.get(run_id)
    if run is None or run.state not in ("running", "asking"):
        raise HTTPException(409, "That run is over.")
    await run.say(body.text, body.choice)


@router.post("/api/runs/{run_id}/stop", status_code=204)
async def stop(run_id: str, studio: AStudio) -> None:
    await studio.runs.stop(run_id)


@router.websocket("/ws/runs/{run_id}")
async def watch_run(websocket: WebSocket, run_id: str, after: int = 0) -> None:
    if not may_connect(websocket.headers.get("origin"), websocket.headers.get("host")):
        await websocket.close(1008)
        return
    await websocket.accept()
    run = websocket.app.state.studio.runs.get(run_id)
    try:
        if run is None:
            for event in await websocket.app.state.studio.runs.events(run_id, after):
                await websocket.send_json(event)
        else:
            async for event in run.watch(after):
                await websocket.send_json(event)
        await websocket.close()
    except (WebSocketDisconnect, RuntimeError):
        pass


# ── What it works with ────────────────────────────────────────────────────────


@router.get("/api/models")
async def list_models(studio: AStudio) -> Json:
    keys = await keys_of(studio.conn)
    entries = await catalogue.all(keys, await servers_of(studio.conn))
    chosen = pick(entries, await SettingsRepository(studio.conn).get("model") or "")
    return {
        "models": [as_json(e) for e in entries],
        "chosen": chosen.id if chosen else None,
        "keys": sorted(keys),
        "eyes": await eyes.can_see(),
    }


@router.get("/api/rules")
async def list_rules(studio: AStudio, project_id: str = "") -> list[Json]:
    async with studio.conn.execute(
        "SELECT id, text, project_id FROM rules WHERE project_id IS NULL OR project_id = ? ORDER BY created_at",
        (project_id,),
    ) as cur:
        return [dict(r) async for r in cur]


class NewRule(BaseModel):
    text: str = Field(min_length=3, max_length=300)
    project_id: str | None = None


@router.post("/api/rules", status_code=201)
async def add_rule(body: NewRule, studio: AStudio) -> Json:
    ident = uuid.uuid4().hex
    await studio.conn.execute(
        "INSERT INTO rules (id, project_id, text, created_at) VALUES (?, ?, ?, ?)",
        (ident, body.project_id, body.text, now()),
    )
    await studio.conn.commit()
    return {"id": ident, "text": body.text, "project_id": body.project_id}


@router.delete("/api/rules/{rule_id}", status_code=204)
async def remove_rule(rule_id: str, studio: AStudio) -> None:
    await studio.conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
    await studio.conn.commit()
