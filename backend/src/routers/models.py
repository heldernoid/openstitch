"""Checking a key, and getting models for Ollama."""

from __future__ import annotations

import json

import httpx
import structlog
from fastapi import APIRouter, WebSocket
from pydantic import BaseModel

from ..agent.catalogue import catalogue
from ..config import config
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

    logger.info("models.pull_start", model=model_name)

    try:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{config.ollama_base_url}/api/pull",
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
        told = "Ollama isn't running on this computer." if away else f"The download failed: {exc}"
        await websocket.send_json({"type": "error", "message": told})
        await websocket.close()
        return

    catalogue.forget()
    await websocket.send_json({"type": "done", "model": model_name})
    await websocket.close()
    logger.info("models.pull_complete", model=model_name)
