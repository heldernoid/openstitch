"""A stand-in for the model, which speaks the real protocol, and a page that's never opened in a browser."""

from __future__ import annotations

import asyncio
import io
import json
import os
import tempfile
import zlib
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
for name in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
    os.environ[name] = ""

from PIL import Image  # noqa: E402

from src.agent import catalogue as catalogue_module  # noqa: E402
from src.agent import fonts  # noqa: E402
from src.agent import photos as photos_module  # noqa: E402
from src.agent.catalogue import Entry  # noqa: E402
from src.agent.eyes import Look, Problem, eyes  # noqa: E402
from src.agent.llm import LLM  # noqa: E402
from src.agent.web import web  # noqa: E402

Json = dict[str, Any]
BIG = "openrouter/test/big"
SMALL = "ollama/tiny:4b"


def call(name: str, /, **arguments: Any) -> Json:
    return {"name": name, "arguments": json.dumps(arguments)}


class Actor(httpx.AsyncBaseTransport):
    """Answers with what the script says: a string, a list of calls, or a status and an error."""

    def __init__(self, script: Callable[[Json], Any]) -> None:
        self.script = script
        self.heard: list[Json] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.heard.append(body)
        answer = self.script(body)
        if asyncio.iscoroutine(answer):
            answer = await answer
        if isinstance(answer, tuple):
            return httpx.Response(answer[0], json={"error": {"message": answer[1]}})
        if request.url.path == "/api/chat":
            lines = [{"message": {"content": answer}}, {"done": True, "prompt_eval_count": 10, "eval_count": 5}]
            return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines))
        return httpx.Response(200, text=self._stream(answer))

    @staticmethod
    def _stream(answer: Any) -> str:
        chunks: list[Json] = []
        if isinstance(answer, str):
            chunks += [{"choices": [{"delta": {"content": answer[i : i + 40]}}]} for i in range(0, len(answer), 40)]
        else:
            for i, c in enumerate(answer):
                first = {"index": i, "id": f"c{i}", "function": {"name": c["name"], "arguments": ""}}
                chunks.append({"choices": [{"delta": {"tool_calls": [first]}}]})
                for at in range(0, len(c["arguments"]), 50):
                    piece = {"index": i, "function": {"arguments": c["arguments"][at : at + 50]}}
                    chunks.append({"choices": [{"delta": {"tool_calls": [piece]}}]})
        chunks.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        chunks.append({"choices": [], "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "cost": 0.01}})
        return "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"


def words_of(body: Json) -> str:
    """All the text in a request."""
    out = []
    for m in body["messages"]:
        content = m.get("content") or ""
        out.append(content if isinstance(content, str) else " ".join(p.get("text", "") for p in content))
    return "\n".join(out)


def told(body: Json) -> str:
    """The last thing said to the model."""
    return words_of({"messages": body["messages"][-1:]})


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[Callable[[str], list[Problem]]]:
    """What the eyes find wrong. Put a function in it to find something."""
    judge: list[Callable[[str], list[Problem]]] = []

    async def look(html: str, device: str = "desktop") -> Look:
        out = io.BytesIO()
        Image.new("RGB", (40, 60), f"#{zlib.crc32(html.encode()) & 0xFFFFFF:06x}").save(out, "JPEG")
        return Look(out.getvalue(), 40, 60, [p for j in judge for p in j(html)])

    async def yes(*_: Any) -> bool:
        return True

    async def press(html: str, device: str) -> list[Json]:
        return []

    async def styles(html: str) -> str:
        return ".btn{}"

    monkeypatch.setattr(eyes, "look", look)
    monkeypatch.setattr(eyes, "press_everything", press)
    monkeypatch.setattr(eyes, "styles", styles)
    monkeypatch.setattr(eyes, "can_see", yes)
    return judge


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    async def entries(*_: Any) -> list[Entry]:
        return [
            Entry(BIG, "Big", "openrouter", good=True, price_in=1, price_out=2),
            Entry(SMALL, "Tiny", "ollama", tools=False, local=True, small=True),
        ]

    async def exists(family: str) -> bool:
        return family != "Imaginary Sans"

    async def none(*_: Any) -> list[Any]:
        return []

    async def nothing(url: str) -> None:
        return None

    monkeypatch.setattr(catalogue_module.catalogue, "all", entries)
    monkeypatch.setattr(fonts, "exists", exists)
    monkeypatch.setattr(web, "get", nothing)
    monkeypatch.setattr(photos_module, "_commons", none)


class App:
    """The whole backend, with a scripted model behind it."""

    def __init__(self, client: Any, studio: Any) -> None:
        self.client, self.studio = client, studio
        self.actor = Actor(lambda _: "Done.")

    def plays(self, script: Callable[[Json], Any]) -> Actor:
        self.actor = Actor(script)
        self.studio.llm = LLM(self.actor)
        return self.actor

    def project(self, **data: Any) -> str:
        return str(self.client.post("/api/projects", json=data).json()["id"])

    def start(self, project: str, prompt: str, **data: Any) -> str:
        made = self.client.post(f"/api/projects/{project}/runs", json={"prompt": prompt, "model": BIG, **data})
        assert made.status_code == 201, made.text
        return str(made.json()["id"])

    def watch(self, run: str, on: Callable[[Json], None] | None = None) -> list[Json]:
        events = []
        with self.client.websocket_connect(f"/ws/runs/{run}") as ws:
            while True:
                event = ws.receive_json()
                events.append(event)
                if on:
                    on(event)
                if event["type"] in ("finished", "failed", "stopped"):
                    return events

    def runs(self, project: str, prompt: str, on: Callable[[Json], None] | None = None, **data: Any) -> list[Json]:
        return self.watch(self.start(project, prompt, **data), on)

    def get(self, project: str) -> Json:
        return dict(self.client.get(f"/api/projects/{project}").json())


@pytest.fixture
def app(seen: Any, offline: None) -> Iterator[App]:
    from starlette.testclient import TestClient

    from src.main import app as asgi

    with TestClient(asgi, base_url="http://localhost") as client:
        client.put("/api/settings/openrouter_api_key", json={"value": "test-key"})
        yield App(client, asgi.state.studio)


@pytest.fixture
async def desk(tmp_path: Path, seen: Any) -> AsyncIterator[Any]:
    from src.agent.desk import Desks
    from src.db.database import Database

    db = Database(str(tmp_path / "desk.db"))
    await db.initialize()
    try:
        await db.conn.execute(
            "INSERT INTO projects (id, name, created_at, updated_at) VALUES ('p', 'Kobbe', '2026-01-01', '2026-01-01')"
        )
        await db.conn.commit()
        yield await Desks(db.conn, tmp_path).get("p")
    finally:
        await db.close()
