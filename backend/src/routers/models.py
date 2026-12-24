"""Where models come from: keys, servers of your own, and downloads for Ollama."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import structlog
from fastapi import APIRouter, HTTPException, Request, WebSocket
from pydantic import BaseModel, Field

from ..agent import servers
from ..agent.catalogue import catalogue
from ..agent.servers import NoServer, Server
from ..origins import may_connect

logger: structlog.BoundLogger = structlog.get_logger()

router = APIRouter()


class KeyCheck(BaseModel):
    provider: str
    key: str


_CHECKS = {
    "openrouter": ("https://openrouter.ai/api/v1/key", "bearer"),
    "openai": ("https://api.openai.com/v1/models", "bearer"),
    "anthropic": ("https://api.anthropic.com/v1/models?limit=1", "x-api-key"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", "x-goog-api-key"),
}


@router.post("/models/check-key")
async def check_key(body: KeyCheck) -> dict[str, bool | str]:
    """Whether a key works, without spending anything."""
    if body.provider not in _CHECKS:
        return {"ok": False, "error": "I don't know that provider."}
    url, how = _CHECKS[body.provider]
    headers = {"Authorization": f"Bearer {body.key}"} if how == "bearer" else {how: body.key}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            answer = await client.get(url, headers={**headers, "anthropic-version": "2023-06-01"})
    except httpx.HTTPError:
        return {"ok": False, "error": "It can't be reached. Check the internet connection."}
    if answer.status_code == 200:
        catalogue.forget()
        return {"ok": True}
    return {
        "ok": False,
        "error": "That key isn't accepted."
        if answer.status_code in (400, 401, 403)
        else f"It answered with {answer.status_code}.",
    }


# ── Servers of your own ───────────────────────────────────────────────────────

_TIGHT = 16_000  # tokens. Below this, a screen and what's needed to draw it don't fit


async def _about(server: Server) -> dict[str, Any]:
    entries = await catalogue.at(server)
    note = ""
    tight = min((e.window for e in entries or [] if server.kind == "openai"), default=_TIGHT)
    if entries is None:
        note = "It isn't answering now."
    elif not entries:
        note = "It has no models yet."
    elif tight < _TIGHT:
        note = f"It only has room for {tight:,} tokens. Start it with 32,768 or more (-c 32768 in llama.cpp)."
    return {
        "id": server.id,
        "name": server.name,
        "url": server.url,
        "kind": server.kind,
        "has_key": bool(server.key),
        "models": len(entries or []),
        "note": note,
    }


class Address(BaseModel):
    url: str = Field(max_length=500)
    key: str = Field("", max_length=500)


@router.get("/models/servers")
async def list_servers(request: Request) -> list[dict[str, Any]]:
    all_of_them = await servers.servers_of(request.app.state.db.conn)
    return list(await asyncio.gather(*(_about(s) for s in all_of_them)))


@router.post("/models/servers")
async def add_server(body: Address, request: Request) -> dict[str, Any]:
    try:
        server = await servers.add(request.app.state.db.conn, body.url, body.key)
    except NoServer as exc:
        return {"ok": False, "error": str(exc)}
    catalogue.forget()
    return {"ok": True, "server": await _about(server)}


@router.put("/models/servers/ollama")
async def move_ollama(body: Address, request: Request) -> dict[str, Any]:
    try:
        server = await servers.move_ollama(request.app.state.db.conn, body.url)
    except NoServer as exc:
        return {"ok": False, "error": str(exc)}
    catalogue.forget()
    return {"ok": True, "server": await _about(server)}


@router.delete("/models/servers/{ident}", status_code=204)
async def remove_server(ident: str, request: Request) -> None:
    if ident == "ollama":
        raise HTTPException(400, "Ollama stays in the list. Its address can be changed.")
    await servers.remove(request.app.state.db.conn, ident)


# ── Downloads ─────────────────────────────────────────────────────────────────


class PullRequest(BaseModel):
    model: str


@router.websocket("/ws/models/pull")
async def pull_model_ws(websocket: WebSocket) -> None:
    """Proxy an Ollama model pull and stream progress frames to the client."""
    if not may_connect(websocket.headers.get("origin"), websocket.headers.get("host")):
        await websocket.close(1008)
        return
    await websocket.accept()

    try:
        raw = await websocket.receive_text()
        req = PullRequest.model_validate_json(raw)
    except Exception as exc:
        await websocket.send_json({"type": "error", "message": f"Invalid request: {exc}"})
        await websocket.close()
        return

    model_name = req.model.strip()
    if not model_name:
        await websocket.send_json({"type": "error", "message": "Model name is required"})
        await websocket.close()
        return

    ollama = (await servers.servers_of(websocket.app.state.db.conn))[0]
    logger.info("models.pull_start", model=model_name)

    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{ollama.url}/api/pull",
                json={"name": model_name, "stream": True},
            ) as resp:
                if resp.status_code != 200:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "message": f"Ollama returned {resp.status_code}",
                        }
                    )
                    await websocket.close()
                    return

                # Ollama answers 200 before it knows whether the model exists. Only its last line says how it went.
                wrong: str | None = "The download stopped early. Try again, it goes on where it stopped."
                async for line in resp.aiter_lines():
                    try:
                        frame = json.loads(line)
                    except ValueError:
                        continue
                    if "error" in frame:
                        missing = "does not exist" in str(frame["error"])
                        wrong = f"Ollama has no model called {model_name}." if missing else str(frame["error"])
                        break
                    await websocket.send_json({"type": "progress", **frame})
                    if frame.get("status") == "success":
                        wrong = None
                        break
        if wrong:
            await websocket.send_json({"type": "error", "message": wrong})
            await websocket.close()
            return

    except Exception as exc:
        logger.error("models.pull_error", model=model_name, error=str(exc))
        away = isinstance(exc, httpx.ConnectError)
        told = f"Ollama isn't answering at {ollama.url}. Is it started?" if away else f"The download failed: {exc}"
        await websocket.send_json({"type": "error", "message": told})
        await websocket.close()
        return

    catalogue.forget()
    await websocket.send_json({"type": "done", "model": model_name})
    await websocket.close()
    logger.info("models.pull_complete", model=model_name)
