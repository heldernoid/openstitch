"""Which models there are, what they can do, and which to use when nobody chose."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import asdict, dataclass
from typing import Any

import httpx
import structlog

from .llm import PROVIDERS, Model
from .servers import Server

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]
_KEEP = 1800.0  # seconds a list stays good
_KEEP_OWN = 10.0  # on your own server, a model can be there the next moment
_ROOM = 32_768  # when a server doesn't say
_NOT_CHAT = re.compile(r"embed|rerank|whisper|\btts\b|bge-|clip", re.IGNORECASE)


@dataclass
class Entry:
    id: str  # provider/model
    name: str
    provider: str
    sees: bool = True
    tools: bool = True
    price_in: float = 0.0  # dollars per million tokens
    price_out: float = 0.0
    window: int = 128_000
    local: bool = False
    small: bool = False  # needs guiding
    good: bool = False  # worth suggesting
    made: int = 0
    place: str = ""  # the name of your own server that has it


# Makers whose newest models draw well, and what the model's name looks like.
_SUGGEST = [
    ("anthropic", r"claude-(opus|sonnet|fable|haiku)-[\d.]+$"),
    ("openai", r"gpt-[\d.]+(-(sol|terra|luna|mini))?$"),
    ("google", r"gemini-[\d.]+-?(neon|pro|flash)(-[\w]+)?$"),
    ("moonshotai", r"kimi-k[\d.]+$"),
    ("z-ai", r"glm-[\d.]+$"),
    ("deepseek", r"deepseek-v[\d.]+(-\w+)?$"),
    ("qwen", r"qwen[\d.]+-[\w-]+$"),
    ("x-ai", r"grok-[\d.]+$"),
    ("mistralai", r"mistral-(large|medium)[\w.-]*$"),
]
_PREFER = [r"anthropic/claude-sonnet", r"anthropic/claude-opus", r"openai/gpt", r"google/gemini"]


def _family(name: str) -> str:
    """The name without its version, so only the newest of each is suggested."""
    return re.sub(r"[-.]?\d[\d.]*(-\d{4,})?", "", name)


class Catalogue:
    def __init__(self) -> None:
        self._kept: dict[str, tuple[float, list[Entry]]] = {}

    def forget(self) -> None:
        self._kept.clear()

    async def all(self, keys: dict[str, str], servers: list[Server]) -> list[Entry]:
        cloud = [(p, keys.get(p, "")) for p in PROVIDERS if keys.get(p)]
        lists = await asyncio.gather(*(self.at(s) for s in servers), *(self._of(p, k) for p, k in cloud))
        return [e for entries in lists for e in entries or []]

    async def at(self, server: Server) -> list[Entry] | None:
        """The models on a server of your own. None when it isn't answering."""
        slot = f"{server.id}:{server.url}:{hash(server.key)}"
        kept = self._kept.get(slot)
        if kept and time.monotonic() - kept[0] < _KEEP_OWN:
            return kept[1]
        try:
            found = await (_ollama(server) if server.kind == "ollama" else _like_openai(server))
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.info("catalogue.away", server=server.name, error=str(exc)[:160])
            self._kept.pop(slot, None)
            return None
        self._kept[slot] = (time.monotonic(), found)
        return found

    async def _of(self, provider: str, key: str) -> list[Entry]:
        slot = f"{provider}:{hash(key)}"
        kept = self._kept.get(slot)
        if kept and time.monotonic() - kept[0] < _KEEP:
            return kept[1]
        try:
            found: list[Entry] = await getattr(self, f"_{provider}")(key)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            logger.info("catalogue.unreachable", provider=provider, error=str(exc)[:160])
            return kept[1] if kept else []
        self._kept[slot] = (time.monotonic(), found)
        return found

    async def _openrouter(self, key: str) -> list[Entry]:
        async with httpx.AsyncClient(timeout=15) as client:
            answer = await client.get("https://openrouter.ai/api/v1/models")
            answer.raise_for_status()
        out = []
        for m in answer.json()["data"]:
            shape, price = m.get("architecture") or {}, m.get("pricing") or {}
            if "text" not in (shape.get("output_modalities") or ["text"]):
                continue
            entry = Entry(
                f"openrouter/{m['id']}",
                str(m.get("name") or m["id"]),
                "openrouter",
                sees="image" in (shape.get("input_modalities") or []),
                tools="tools" in (m.get("supported_parameters") or []),
                price_in=max(0.0, float(price.get("prompt") or 0)) * 1e6,
                price_out=max(0.0, float(price.get("completion") or 0)) * 1e6,
                window=int(m.get("context_length") or 128_000),
                made=int(m.get("created") or 0),
            )
            entry.small = not entry.tools
            out.append(entry)
        _suggest(out)
        return out

    async def _openai(self, key: str) -> list[Entry]:
        async with httpx.AsyncClient(timeout=15) as client:
            answer = await client.get("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"})
            answer.raise_for_status()
        out = [
            Entry(f"openai/{m['id']}", m["id"], "openai", made=int(m.get("created") or 0))
            for m in answer.json()["data"]
            if re.fullmatch(r"(gpt-[5-9][\w.]*|o\d)(-[a-z]+)?", m["id"])
        ]
        _suggest(out)
        return out

    async def _anthropic(self, key: str) -> list[Entry]:
        async with httpx.AsyncClient(timeout=15) as client:
            answer = await client.get(
                "https://api.anthropic.com/v1/models?limit=50",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            )
            answer.raise_for_status()
        listed = answer.json()["data"]
        out = [
            Entry(
                f"anthropic/{m['id']}",
                m.get("display_name") or m["id"],
                "anthropic",
                window=200_000,
                made=len(listed) - i,
            )
            for i, m in enumerate(listed)
        ]
        _suggest(out)
        return out

    async def _gemini(self, key: str) -> list[Entry]:
        async with httpx.AsyncClient(timeout=15) as client:
            answer = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": key}
            )
            answer.raise_for_status()
        out = [
            Entry(
                f"gemini/{m['name'].split('/')[-1]}",
                m.get("displayName") or m["name"],
                "gemini",
                window=int(m.get("inputTokenLimit") or 128_000),
                made=i,
            )
            for i, m in enumerate(answer.json()["models"])
            if "generateContent" in m.get("supportedGenerationMethods", [])
            and "gemini" in m["name"]
            and not re.search(r"image|tts|audio|live|embedding", m["name"])
        ]
        _suggest(out)
        return out


async def _ollama(server: Server) -> list[Entry]:
    async with httpx.AsyncClient(timeout=4, headers=server.headers) as client:
        answer = await client.get(f"{server.url}/api/tags")
        answer.raise_for_status()
        names = [m["name"] for m in answer.json().get("models", [])]
        told = await asyncio.gather(*(client.post(f"{server.url}/api/show", json={"model": n}) for n in names))
    out = []
    for name, shown in zip(names, told, strict=True):
        about: Json = shown.json() if shown.status_code == 200 else {}
        can = about.get("capabilities") or []
        if "embedding" in can:
            continue
        info = about.get("model_info") or {}
        out.append(
            _own(
                server,
                name,
                sees="vision" in can,
                tools="tools" in can,
                window=next((int(v) for k, v in info.items() if k.endswith(".context_length")), 8192),
                size=_billions(str((about.get("details") or {}).get("parameter_size") or "")),
            )
        )
    return out


async def _like_openai(server: Server) -> list[Entry]:
    """What a model can do isn't in OpenAI's list. llama.cpp, vLLM and LM Studio each say it somewhere."""
    root = server.url.removesuffix("/v1")
    async with httpx.AsyncClient(timeout=4, headers=server.headers) as client:
        answer = await client.get(f"{server.url}/models")
        answer.raise_for_status()
        listed: list[Json] = answer.json()["data"]
        props, studio = await asyncio.gather(_extra(client, f"{root}/props"), _extra(client, f"{root}/api/v0/models"))
    more = {m["id"]: m for m in studio.get("data") or [] if isinstance(m, dict) and "id" in m}
    out = []
    for m in listed:
        name, also = str(m["id"]), more.get(m["id"], {})
        if _NOT_CHAT.search(name) or also.get("type") == "embeddings":
            continue
        meta = m.get("meta") or {}
        # Only when there's one model do the server's own settings say something about it.
        alone = props if len(listed) == 1 else {}
        room = (
            meta.get("n_ctx")
            or (alone.get("default_generation_settings") or {}).get("n_ctx")
            or m.get("max_model_len")
            or also.get("loaded_context_length")
            or also.get("max_context_length")
            or m.get("context_length")
        )
        tools = (alone.get("chat_template_caps") or {}).get("supports_tools")
        if tools is None and "capabilities" in also:
            tools = "tool_use" in also["capabilities"]
        out.append(
            _own(
                server,
                name,
                sees="image" in ((m.get("architecture") or {}).get("input_modalities") or [])
                or bool((alone.get("modalities") or {}).get("vision"))
                or also.get("type") == "vlm",
                # Nobody says. Then it's tried, and asked in words when the server doesn't take tools.
                tools=tools is not False,
                window=int(room or _ROOM),
                size=float(meta.get("n_params") or 0) / 1e9 or _size_in(name),
            )
        )
    return out


async def _extra(client: httpx.AsyncClient, url: str) -> Json:
    try:
        answer = await client.get(url)
        told = answer.json() if answer.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        return {}
    return told if isinstance(told, dict) else {}


def _own(server: Server, name: str, *, sees: bool, tools: bool, window: int, size: float) -> Entry:
    return Entry(
        f"{server.id}/{name}",
        # llama.cpp without a name for the model gives the file's.
        re.sub(r"^.*[/\\]|\.gguf$", "", name) if name.endswith(".gguf") else name,
        server.id,
        sees=sees,
        tools=tools,
        window=window,
        local=True,
        # Led when it's small, and when nobody can say how large it is.
        small=size < 24 or not tools,
        good=True,
        place=server.place,
    )


def _size_in(name: str) -> float:
    """Billions of parameters, from names like Qwen3-30B-A3B."""
    found = re.search(r"(?<![\w.])(\d+(?:\.\d+)?)b(?![a-z])", name, re.IGNORECASE)
    return float(found.group(1)) if found else 0.0


def _billions(size: str) -> float:
    found = re.match(r"([\d.]+)\s*([BM])", size.upper())
    return float(found.group(1)) / (1 if found.group(2) == "B" else 1000) if found else 0.0


def _suggest(entries: list[Entry]) -> None:
    """Marks the newest of every family worth suggesting."""
    newest: dict[str, Entry] = {}
    for e in entries:
        plain = e.id.split("/", 1)[1]
        maker, _, name = plain.partition("/") if "/" in plain else ("", "", plain)
        fits = any((not maker or maker == m) and re.fullmatch(p, name) for m, p in _SUGGEST)
        if fits and e.tools and e.sees:
            family = maker + _family(name)
            if family not in newest or newest[family].made < e.made:
                newest[family] = e
    for e in newest.values():
        e.good = True


def pick(entries: list[Entry], wanted: str) -> Entry | None:
    """The model that was asked for, or the best guess when it isn't there."""
    by_id = {e.id: e for e in entries}
    if wanted in by_id:
        return by_id[wanted]
    if f"ollama/{wanted}" in by_id:
        return by_id[f"ollama/{wanted}"]
    if wanted and Model(wanted).own:
        # Somebody who chose a model of their own never gets a bill because their server is off.
        entries = [e for e in entries if e.local]
    good = [e for e in entries if e.good]
    for pattern in _PREFER:
        found = [e for e in good if re.search(pattern, e.id)]
        if found:
            return max(found, key=lambda e: e.made)
    return next(iter(good or entries), None)


def as_model(entry: Entry, keys: dict[str, str], servers: list[Server]) -> Model:
    server = next((s for s in servers if s.id == entry.provider), None)
    return Model(
        entry.id,
        key=server.key if server else keys.get(entry.provider, ""),
        base=server.url if server else "",
        kind=server.kind if server else "openai",
        place=server.name if server else "",
        sees=entry.sees,
        tools=entry.tools,
        price_in=entry.price_in / 1e6,
        price_out=entry.price_out / 1e6,
        window=entry.window,
    )


def as_json(entry: Entry) -> Json:
    return asdict(entry)


catalogue = Catalogue()
