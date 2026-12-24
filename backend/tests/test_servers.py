"""Servers of your own: found by their address, listed with what they can do, and talked to without a key."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import aiosqlite
import httpx
import pytest

from src.agent import catalogue as catalogue_module
from src.agent import servers
from src.agent.catalogue import Catalogue, Entry, as_json, as_model, pick
from src.agent.llm import LLM, Message, Model, ModelError, Tool
from src.agent.servers import NoServer
from src.db.database import Database

from .conftest import BIG, Actor, App

Json = dict[str, Any]

LLAMA = {
    "/v1/models": {
        "data": [
            {
                "id": "/models/Qwen3.5-4B-Q4.gguf",
                "owned_by": "llamacpp",
                "architecture": {"input_modalities": ["text", "image"]},
                "meta": {"n_ctx": 8192, "n_params": 4205751296},
            }
        ]
    },
    "/props": {"modalities": {"vision": True}, "chat_template_caps": {"supports_tools": True}},
}
VLLM = {"/v1/models": {"data": [{"id": "Qwen/Qwen3-30B-A3B", "owned_by": "vllm", "max_model_len": 65536}]}}
STUDIO = {
    "/v1/models": {"data": [{"id": "gemma-4-27b"}, {"id": "nomic-embed-text"}, {"id": "tiny-1b"}]},
    "/api/v0/models": {
        "data": [
            {"id": "gemma-4-27b", "type": "vlm", "max_context_length": 131072, "capabilities": ["tool_use"]},
            {"id": "tiny-1b", "type": "llm", "max_context_length": 4096, "capabilities": []},
        ]
    },
}
OLLAMA = {
    "/api/version": {"version": "0.40.0"},
    "/api/tags": {"models": [{"name": "qwen3.5:4b"}]},
    "/api/show": {"capabilities": ["tools", "vision"], "details": {"parameter_size": "4.2B"}},
    "/v1/models": {"data": [{"id": "qwen3.5:4b"}]},
}

Net = Callable[[dict[str, Json]], None]


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> Net:
    """A small network: what each host:port answers. Everything else is switched off."""
    real, hosts = httpx.AsyncClient, dict[str, Json]()

    def answer(request: httpx.Request) -> httpx.Response:
        there = hosts.get(request.url.netloc.decode())
        if there is None:
            raise httpx.ConnectError("refused")
        if there.get("key") and request.headers.get("authorization") != f"Bearer {there['key']}":
            return httpx.Response(401, json={"error": "no"})
        told = there.get(request.url.path)
        return httpx.Response(200, json=told) if told is not None else httpx.Response(404, json={"error": "no"})

    def client(**how: Any) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(answer), **how)

    monkeypatch.setattr(servers.httpx, "AsyncClient", client)
    monkeypatch.setattr(servers, "_in_docker", lambda: False)
    monkeypatch.setattr(servers.config, "ollama_base_url", "http://localhost:11434")
    return hosts.update


@pytest.fixture
async def conn(tmp_path: Path) -> AsyncIterator[aiosqlite.Connection]:
    db = Database(str(tmp_path / "s.db"))
    await db.initialize()
    yield db.conn
    await db.close()


@pytest.mark.parametrize(
    ("written", "meant"),
    [
        ("localhost:8080", "http://localhost:8080"),
        (" http://10.0.0.2:8080/ ", "http://10.0.0.2:8080"),
        ("http://10.0.0.2:8080/v1/chat/completions", "http://10.0.0.2:8080/v1"),
        ("https://box.local/llm/v1/models", "https://box.local/llm/v1"),
        ("http://[::1]:8080", "http://[::1]:8080"),
    ],
)
def test_an_address_can_be_written_in_many_ways(written: str, meant: str) -> None:
    assert servers.tidy(written) == meant


@pytest.mark.parametrize(
    "wrong", ["", "ftp://box", "file:///etc/passwd", "http://a b", "http://me:pw@box", "box:99999"]
)
def test_what_is_not_an_address_is_refused(wrong: str) -> None:
    with pytest.raises(NoServer, match="isn't an address"):
        servers.tidy(wrong)


async def test_what_is_there_is_found_out(net: Net) -> None:
    net({"localhost:8080": LLAMA, "10.0.0.2:8000": VLLM, "localhost:1234": STUDIO, "10.0.0.3:11434": OLLAMA})
    found = [await servers.find(a) for a in ("localhost:8080", "10.0.0.2:8000", "localhost:1234", "10.0.0.3:11434/v1")]
    assert [(s.name, s.kind, s.url) for s in found] == [
        ("llama.cpp", "openai", "http://localhost:8080/v1"),
        ("vLLM on 10.0.0.2", "openai", "http://10.0.0.2:8000/v1"),
        ("LM Studio", "openai", "http://localhost:1234/v1"),
        ("Ollama on 10.0.0.3", "ollama", "http://10.0.0.3:11434"),
    ]


async def test_why_an_address_does_not_work_is_said(net: Net) -> None:
    net({"a:1": {"/": {}}, "b:1": {**VLLM, "key": "right"}})
    for address, key, why in (
        ("off:1", "", "Nothing is answering"),
        ("a:1", "", "not like a model server"),
        ("b:1", "", "asks for a key"),
        ("b:1", "wrong", "doesn't accept that key"),
    ):
        with pytest.raises(NoServer, match=why):
            await servers.find(address, key)
    assert (await servers.find("b:1", "right")).key == "right"


async def test_in_docker_localhost_is_the_computer_around_it(net: Net, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(servers, "_in_docker", lambda: True)
    net({"host.docker.internal:8080": LLAMA})
    found = await servers.find("localhost:8080")
    assert found.url == "http://host.docker.internal:8080/v1" and found.name == "llama.cpp"
    with pytest.raises(NoServer, match="0.0.0.0"):
        await servers.find("localhost:9")


async def test_models_are_listed_with_what_they_can_do(net: Net, conn: aiosqlite.Connection) -> None:
    net({"localhost:8080": LLAMA, "10.0.0.2:8000": VLLM, "localhost:1234": STUDIO, "localhost:11434": OLLAMA})
    for address in ("localhost:8080", "10.0.0.2:8000", "localhost:1234"):
        await servers.add(conn, address)
    there = await servers.servers_of(conn)
    assert [s.id == "ollama" for s in there] == [True, False, False, False]
    found = {e.name: e for e in await Catalogue().all({}, there)}
    assert list(found) == ["qwen3.5:4b", "Qwen3.5-4B-Q4", "Qwen/Qwen3-30B-A3B", "gemma-4-27b", "tiny-1b"]
    assert found["qwen3.5:4b"].id == "ollama/qwen3.5:4b" and found["qwen3.5:4b"].place == ""
    llama, vllm, gemma, tiny = list(found.values())[1:]
    assert (llama.sees, llama.tools, llama.window, llama.small, llama.place) == (True, True, 8192, True, "llama.cpp")
    assert (vllm.sees, vllm.window, vllm.small, vllm.place) == (False, 65536, False, "vLLM on 10.0.0.2")
    assert (gemma.sees, gemma.tools, gemma.window, gemma.small) == (True, True, 131072, False)
    assert (tiny.tools, tiny.small) == (False, True)
    assert all(e.local and e.price_out == 0 for e in found.values())


async def test_a_model_knows_where_it_lives(net: Net, conn: aiosqlite.Connection) -> None:
    net({"b:1": {**VLLM, "key": "secret-key"}})
    server = await servers.add(conn, "b:1", "secret-key")
    there = await servers.servers_of(conn)
    [entry] = await Catalogue().all({}, there)
    assert "secret-key" not in json.dumps(as_json(entry))
    model = as_model(entry, {}, there)
    assert (model.name, model.provider) == ("Qwen/Qwen3-30B-A3B", server.id)
    assert (model.base, model.key, model.kind, model.own) == ("http://b:1/v1", "secret-key", "openai", True)


async def test_ollama_can_move_and_come_back(net: Net, conn: aiosqlite.Connection) -> None:
    net({"10.0.0.3:11434": OLLAMA, "localhost:8080": LLAMA, "localhost:11434": OLLAMA})
    await servers.move_ollama(conn, "10.0.0.3:11434")
    [ollama] = await servers.servers_of(conn)
    assert (ollama.id, ollama.url, ollama.name) == ("ollama", "http://10.0.0.3:11434", "Ollama on 10.0.0.3")
    with pytest.raises(NoServer, match="isn't Ollama"):
        await servers.move_ollama(conn, "localhost:8080")
    with pytest.raises(NoServer, match="already"):
        await servers.add(conn, "10.0.0.3:11434")
    await servers.move_ollama(conn, "")
    assert (await servers.servers_of(conn))[0].url == "http://localhost:11434"


async def test_two_of_the_same_kind_have_different_names(net: Net, conn: aiosqlite.Connection) -> None:
    net({"localhost:8080": LLAMA, "localhost:8081": LLAMA})
    for port in (8080, 8081, 8080):
        await servers.add(conn, f"localhost:{port}")
    assert sorted(s.name for s in (await servers.servers_of(conn))[1:]) == ["llama.cpp", "llama.cpp on localhost:8081"]


def test_a_bill_never_comes_because_your_own_server_is_off() -> None:
    paid = Entry(BIG, "Big", "openrouter", good=True, price_out=2)
    free = Entry("ollama/tiny:4b", "Tiny", "ollama", local=True)
    for wanted in ("server-1234/llama", "ollama/gone:4b"):
        assert pick([paid], wanted) is None
        assert pick([paid, free], wanted) is free
    assert pick([paid, free], "openrouter/gone") is paid
    assert pick([paid, free], "") is paid


# ── Talking to one ────────────────────────────────────────────────────────────

OWN = Model("server-1/qwen", base="http://box:8080/v1", place="llama.cpp")
ASK = [Message("user", "Hello")]
TOOLS = [Tool("draw", "Draws", {"type": "object", "properties": {"name": {"type": "string"}}})]


async def test_no_key_is_needed_and_none_is_sent() -> None:
    asked: list[httpx.Request] = []

    class Listening(Actor):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            asked.append(request)
            return await super().handle_async_request(request)

    actor = Listening(lambda _: "Hi")
    assert (await LLM(actor).ask(OWN, ASK)).text == "Hi"
    assert str(asked[0].url) == "http://box:8080/v1/chat/completions" and "authorization" not in asked[0].headers
    assert actor.heard[0]["model"] == "qwen" and actor.heard[0]["chat_template_kwargs"] == {"enable_thinking": False}


@pytest.mark.parametrize(
    ("status", "said"),
    [(500, "tools param requires --jinja flag"), (400, '"auto" tool choice requires --enable-auto-tool-choice')],
)
async def test_a_server_started_without_tools_is_asked_in_words(status: int, said: str) -> None:
    def script(body: Json) -> Any:
        return (
            (status, said)
            if body.get("tools")
            else '<tool_call>{"name":"draw","arguments":{"name":"Home"}}</tool_call>'
        )

    actor = Actor(script)
    reply = await LLM(actor).ask(OWN, ASK, TOOLS)
    assert reply.calls[0].arguments == {"name": "Home"} and len(actor.heard) == 2


async def test_what_a_server_does_not_know_is_left_out() -> None:
    def script(body: Json) -> Any:
        if "response_format" in body:
            return 400, "'response_format.type' must be 'json_schema' or 'text'"
        if "chat_template_kwargs" in body:
            return 400, "Unknown field: chat_template_kwargs"
        return '{"ok": true}'

    assert (await LLM(Actor(script)).ask(OWN, ASK, as_json=True)).text == '{"ok": true}'


async def test_trouble_with_your_own_server_is_said_with_its_name() -> None:
    def off(_: Json) -> Any:
        raise httpx.ConnectError("refused")

    with pytest.raises(ModelError, match="llama.cpp isn't answering at http://box:8080/v1"):
        await LLM(Actor(off)).ask(OWN, ASK)
    full = (400, "request (9000 tokens) exceeds the available context size (4096 tokens), try increasing it")
    with pytest.raises(ModelError, match="too little room"):
        await LLM(Actor(lambda _: full)).ask(OWN, ASK)


async def test_a_second_ollama_is_spoken_to_like_the_first() -> None:
    actor = Actor(lambda _: "Hi")
    model = Model("server-2/qwen:4b", base="http://box:11434", kind="ollama")
    assert (await LLM(actor).ask(model, ASK)).text == "Hi"
    assert "options" in actor.heard[0] and actor.heard[0]["model"] == "qwen:4b"


# ── From the app ──────────────────────────────────────────────────────────────


def test_servers_are_added_and_removed_without_showing_a_key(app: App, net: Net) -> None:
    catalogue_module.catalogue.forget()
    net({"b:1": {**VLLM, "key": "secret-key"}, "localhost:8080": LLAMA})
    at = "/api/models/servers"
    wrong = app.client.post(at, json={"url": "off:1"}).json()
    assert wrong["ok"] is False and "Nothing is answering" in wrong["error"]
    assert app.client.post(at, json={"url": "b:1", "key": "secret-key"}).json()["ok"]
    assert "8,192" in app.client.post(at, json={"url": "localhost:8080"}).json()["server"]["note"]
    listed = app.client.get(at)
    assert [(s["name"], s["has_key"], s["models"]) for s in listed.json()] == [
        ("Ollama", False, 0),
        ("vLLM on b", True, 1),
        ("llama.cpp", False, 1),
    ]
    assert listed.json()[0]["note"] == "It isn't answering now."
    everything = listed.text + app.client.get("/api/settings").text + app.client.get("/api/models").text
    assert "secret-key" not in everything
    assert app.client.put("/api/settings/servers", json={"value": "[]"}).status_code == 400
    assert app.client.delete(f"{at}/{listed.json()[1]['id']}").status_code == 204
    assert app.client.delete(f"{at}/ollama").status_code == 400
    assert len(app.client.get(at).json()) == 2
