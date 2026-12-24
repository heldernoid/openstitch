"""Model servers of your own: Ollama, llama.cpp, LM Studio, vLLM, and anything else that speaks like OpenAI.

People give an address. What's there, and how to talk to it, is found out here.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import aiosqlite
import httpx

from ..config import config
from ..db.repositories.settings import SettingsRepository

Kind = Literal["ollama", "openai"]
# Settings that hold servers. They're read and changed here only, because there can be keys in them.
KEPT, OLLAMA_AT = "servers", "ollama_url"
_HERE = ("localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal")
_MAKERS = {"llamacpp": "llama.cpp", "vllm": "vLLM", "sglang": "SGLang"}


class NoServer(Exception):
    """Why an address doesn't work, in plain words."""


@dataclass(frozen=True)
class Server:
    id: str  # "ollama" for the one that's always there, "server-…" for the others
    name: str
    url: str  # for Ollama its root, for the others where /models and /chat/completions are
    kind: Kind = "ollama"
    key: str = ""

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    @property
    def place(self) -> str:
        """What to call it in the list of models. Nothing for Ollama on this computer, which is the usual."""
        return "" if self.id == "ollama" and _host(self.url) in _HERE else self.name


def _host(url: str) -> str:
    return urlsplit(url).hostname or ""


def _in_docker() -> bool:
    return Path("/.dockerenv").exists()


def the_ollama(url: str = "") -> Server:
    url = (url or config.ollama_base_url).rstrip("/")
    return Server("ollama", "Ollama" if _host(url) in _HERE else f"Ollama on {_host(url)}", url)


async def servers_of(conn: aiosqlite.Connection) -> list[Server]:
    settings = await SettingsRepository(conn).get_all()
    added = [Server(**s) for s in json.loads(settings.get(KEPT) or "[]")]
    return [the_ollama(settings.get(OLLAMA_AT, "")), *added]


async def _write(conn: aiosqlite.Connection, servers: list[Server]) -> None:
    await SettingsRepository(conn).set(KEPT, json.dumps([asdict(s) for s in servers if s.id != "ollama"]))


async def add(conn: aiosqlite.Connection, address: str, key: str = "") -> Server:
    found = await find(address, key)
    servers = await servers_of(conn)
    same = next((s for s in servers if s.url == found.url), None)
    if same and same.id == "ollama":
        raise NoServer("That one is here already. It's the Ollama above.")
    if any(s.name == found.name for s in servers if s is not same):
        found = replace(found, name=f"{found.name.split(' on ')[0]} on {urlsplit(found.url).netloc}")
    if same:  # the same server again, perhaps with another key
        found = replace(found, id=same.id)
    await _write(conn, [*(s for s in servers if s is not same), found])
    return found


async def move_ollama(conn: aiosqlite.Connection, address: str) -> Server:
    """Another address for Ollama. Nothing goes back to the usual one."""
    if not address.strip():
        await SettingsRepository(conn).set(OLLAMA_AT, "")
        return the_ollama()
    found = await find(address)
    if found.kind != "ollama":
        raise NoServer(f"That answers, but it isn't Ollama. It looks like {found.name}. Add it as another server.")
    await SettingsRepository(conn).set(OLLAMA_AT, found.url)
    return the_ollama(found.url)


async def remove(conn: aiosqlite.Connection, ident: str) -> None:
    await _write(conn, [s for s in await servers_of(conn) if s.id != ident])


# ── Finding out what's at an address ──────────────────────────────────────────


def tidy(address: str) -> str:
    """However somebody writes it: with or without http, /v1, or the whole path from an example."""
    address = address.strip()
    if "://" not in address:
        address = f"http://{address}"
    try:
        parts = urlsplit(address)
        parts.port  # noqa: B018  (reading it is what checks it)
    except ValueError:
        parts = urlsplit("")
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc or " " in address:
        raise NoServer("That isn't an address I can use. It looks like http://192.168.1.20:8080.")
    path = re.sub(r"/(chat/completions|completions|models|api/tags|api/chat)$", "", parts.path.rstrip("/"))
    return f"{parts.scheme}://{parts.netloc}{path}"


async def find(address: str, key: str = "") -> Server:
    base = tidy(address)
    tries = [base]
    host = _host(base)
    if _in_docker() and host in ("localhost", "127.0.0.1"):
        # In Docker, localhost is the container. People mean the computer it runs on.
        tries.insert(0, base.replace(host, "host.docker.internal", 1))
    trouble = ""
    async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=5)) as client:
        for url in tries:
            try:
                return await _ask(client, url, key.strip())
            except httpx.TransportError as exc:
                if "CERTIFICATE" in str(exc).upper():
                    trouble = f"The certificate at {base} isn't one this computer trusts."
    raise NoServer(
        trouble
        or f"Nothing is answering at {base}. Is it started?"
        + (
            " OpenStitch runs in Docker, so a server on this computer must listen on 0.0.0.0, not only on localhost."
            if len(tries) > 1
            else ""
        )
    )


async def _ask(client: httpx.AsyncClient, url: str, key: str) -> Server:
    ident = f"server-{uuid.uuid4().hex[:8]}"
    root = url.removesuffix("/v1")
    where = "" if _host(url) in _HERE else f" on {_host(url)}"
    server = Server(ident, "", root, "ollama", key)
    # Ollama's own way comes first: with it, thinking can be turned off and room asked for.
    if _json(await client.get(f"{root}/api/version")).get("version"):
        tags = await client.get(f"{root}/api/tags", headers=server.headers)
        if isinstance(_json(tags).get("models"), list):
            return replace(server, name=f"Ollama{where}")
    for base in dict.fromkeys((f"{root}/v1", url)):
        answer = await client.get(f"{base}/models", headers=server.headers)
        if answer.status_code in (401, 403):
            raise NoServer("It doesn't accept that key." if key else "It asks for a key. Fill that in too.")
        listed = _json(answer).get("data")
        if isinstance(listed, list):
            maker = str((listed[0] if listed and isinstance(listed[0], dict) else {}).get("owned_by") or "").lower()
            name = _MAKERS.get(maker, "")
            if not name and isinstance(_json(await client.get(f"{root}/api/v0/models")).get("data"), list):
                name = "LM Studio"
            name = f"{name}{where}" if name else urlsplit(url).netloc
            return Server(ident, name, base, "openai", key)
    raise NoServer(
        f"Something answers at {url}, but not like a model server. Ollama and servers that speak like OpenAI work."
    )


def _json(answer: httpx.Response) -> dict[str, object]:
    try:
        told = answer.json() if answer.status_code == 200 else {}
    except ValueError:
        return {}
    return told if isinstance(told, dict) else {}
