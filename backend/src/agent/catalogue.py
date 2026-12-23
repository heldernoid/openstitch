"""Which models there are, what they can do, and which to use when nobody chose."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import asdict, dataclass
from typing import Any

import httpx
import structlog

from ..config import config
from .llm import PROVIDERS, Model

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]
_KEEP = 1800.0  # seconds a list stays good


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

    async def all(self, keys: dict[str, str]) -> list[Entry]:
        wanted = [("ollama", ""), *((p, keys.get(p, "")) for p in PROVIDERS if p != "ollama" and keys.get(p))]
        lists = await asyncio.gather(*(self._of(p, k) for p, k in wanted))
        return [e for entries in lists for e in entries]

    async def _of(self, provider: str, key: str) -> list[Entry]:
        slot = f"{provider}:{hash(key)}"
        kept = self._kept.get(slot)
        if kept and time.monotonic() - kept[0] < (_KEEP if provider != "ollama" else 10):
            return kept[1]
        try:
            found: list[Entry] = await getattr(self, f"_{provider}")(key)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            if provider != "ollama":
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

    async def _ollama(self, _: str) -> list[Entry]:
        base = config.ollama_base_url.rstrip("/")
        async with httpx.AsyncClient(timeout=4) as client:
            answer = await client.get(f"{base}/api/tags")
            answer.raise_for_status()
            names = [m["name"] for m in answer.json().get("models", [])]
            told = await asyncio.gather(*(client.post(f"{base}/api/show", json={"model": n}) for n in names))
        out = []
        for name, shown in zip(names, told, strict=True):
            about: Json = shown.json() if shown.status_code == 200 else {}
            can = about.get("capabilities") or []
            if "embedding" in can:
                continue
            info = about.get("model_info") or {}
            window = next((int(v) for k, v in info.items() if k.endswith(".context_length")), 8192)
            size = _billions(str((about.get("details") or {}).get("parameter_size") or ""))
            out.append(
                Entry(
                    f"ollama/{name}",
                    name,
                    "ollama",
                    sees="vision" in can,
                    tools="tools" in can,
                    window=window,
                    local=True,
                    small=size < 24 or "tools" not in can,
                    good=True,
                )
            )
        return out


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
    good = [e for e in entries if e.good]
    for pattern in _PREFER:
        found = [e for e in good if re.search(pattern, e.id)]
        if found:
            return max(found, key=lambda e: e.made)
    return next(iter(good or entries), None)


def as_model(entry: Entry, keys: dict[str, str]) -> Model:
    return Model(
        entry.id,
        key=keys.get(entry.provider, ""),
        sees=entry.sees,
        tools=entry.tools,
        price_in=entry.price_in / 1e6,
        price_out=entry.price_out / 1e6,
        window=entry.window,
    )


def as_json(entry: Entry) -> Json:
    return asdict(entry)


catalogue = Catalogue()
