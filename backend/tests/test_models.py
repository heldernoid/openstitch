"""Downloading a model says how it really went."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from src.agent.servers import Server, the_ollama
from src.routers import models


async def at_home(_: Any) -> list[Server]:
    return [the_ollama("http://localhost:11434")]


def pulled(monkeypatch: pytest.MonkeyPatch, *lines: dict[str, Any]) -> dict[str, Any]:
    body = "\n".join(json.dumps(line) for line in lines).encode()
    real = httpx.AsyncClient
    answers = httpx.MockTransport(lambda _: httpx.Response(200, content=body))
    monkeypatch.setattr(models.httpx, "AsyncClient", lambda **k: real(transport=answers, **k))
    monkeypatch.setattr(models.servers, "servers_of", at_home)
    app = FastAPI()
    app.state.db = SimpleNamespace(conn=None)
    app.include_router(models.router)
    with TestClient(app).websocket_connect("/ws/models/pull") as socket:
        socket.send_json({"model": "some:4b"})
        while (told := socket.receive_json())["type"] == "progress":
            pass
    return dict(told)


def test_a_model_that_arrives(monkeypatch: pytest.MonkeyPatch) -> None:
    assert pulled(monkeypatch, {"status": "pulling manifest"}, {"status": "success"})["type"] == "done"


def test_a_model_that_doesnt_exist(monkeypatch: pytest.MonkeyPatch) -> None:
    told = pulled(monkeypatch, {"status": "pulling manifest"}, {"error": "pull model manifest: file does not exist"})
    assert told == {"type": "error", "message": "Ollama has no model called some:4b."}


def test_a_download_that_breaks_off(monkeypatch: pytest.MonkeyPatch) -> None:
    assert pulled(monkeypatch, {"status": "downloading"})["type"] == "error"
