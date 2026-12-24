"""One way to talk to every model: streaming words, tools and pictures, whoever serves it."""

from __future__ import annotations

import asyncio
import base64
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
import structlog

from ..config import config

logger: structlog.BoundLogger = structlog.get_logger()

Json = dict[str, Any]
Heard = Callable[[Literal["text", "thinking"], str], Awaitable[None]]

_BASES = {
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}
PROVIDERS = (*_BASES, "ollama")
_NAMES = {
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "gemini": "Gemini",
    "ollama": "Ollama",
}
_THINK = re.compile(r"<think(?:ing)?>.*?(?:</think(?:ing)?>|\Z)", re.DOTALL | re.IGNORECASE)
_TOOL_TEXT = re.compile(
    r"```(?:tool|tool_call|json)?\s*(\{.*?\})\s*```|<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL
)
# llama.cpp and vLLM only take tools when they were started for it, and say so in these ways.
_TOOLS_OFF = re.compile(r"--jinja|tools? param|tool choice requires|enable-auto-tool-choice", re.IGNORECASE)
_SECRET = re.compile(r"(?:sk|key|AIza)[-\w]{12,}")


class ModelError(Exception):
    """Something a person can act on, in plain words."""

    def __init__(self, message: str, *, again: bool = False) -> None:
        super().__init__(message)
        self.again = again


@dataclass
class Model:
    """Which model, where it lives and what it can do. `ident` is "provider/model"."""

    ident: str
    key: str = ""
    base: str = ""
    sees: bool = True
    tools: bool = True
    price_in: float = 0.0  # dollars per token
    price_out: float = 0.0
    window: int = 128_000
    kind: Literal["ollama", "openai"] = "openai"  # how a server of your own is spoken to
    place: str = ""  # what that server is called

    @property
    def provider(self) -> str:
        head = self.ident.split("/", 1)[0]
        return head if head in PROVIDERS or head.startswith("server-") else "ollama"

    @property
    def name(self) -> str:
        head, _, rest = self.ident.partition("/")
        return rest if head == self.provider else self.ident

    @property
    def own(self) -> bool:
        """On a server of your own, which costs nothing and may not need a key."""
        return self.provider not in _BASES

    @property
    def who(self) -> str:
        return self.place or _NAMES.get(self.provider, "Your server")


@dataclass
class Call:
    id: str
    name: str
    arguments: Json
    broken: str = ""  # why the arguments couldn't be read


@dataclass
class Reply:
    text: str = ""
    calls: list[Call] = field(default_factory=list)
    stopped: str = ""  # "length" when it ran out of room
    tokens_in: int = 0
    tokens_out: int = 0
    dollars: float = 0.0


@dataclass
class Message:
    role: Literal["system", "user", "assistant", "tool"]
    text: str = ""
    pictures: list[bytes] = field(default_factory=list)  # JPEG or PNG
    calls: list[Call] = field(default_factory=list)
    answers: str = ""  # the id of the call this is the result of
    about: str = ""  # what a picture shows, so older ones can be dropped


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: Json

    def as_function(self) -> Json:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


# ── Messages, as each side wants them ─────────────────────────────────────────


def _data_url(picture: bytes) -> str:
    kind = "png" if picture.startswith(b"\x89PNG") else "jpeg"
    return f"data:image/{kind};base64,{base64.b64encode(picture).decode()}"


def _as_openai(messages: list[Message], sees: bool, native: bool) -> list[Json]:
    out: list[Json] = []
    held: list[bytes] = []

    def let_go() -> None:
        # Pictures can't travel in a tool result everywhere, so they follow it.
        if held:
            out.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "The pictures from above."},
                        *({"type": "image_url", "image_url": {"url": _data_url(p)}} for p in held),
                    ],
                }
            )
            held.clear()

    for m in messages:
        if m.role == "tool":
            if native:
                out.append({"role": "tool", "tool_call_id": m.answers, "content": m.text or "Done."})
            else:
                out.append({"role": "user", "content": f"Result:\n{m.text or 'Done.'}"})
            if sees:
                held.extend(m.pictures)
            continue
        let_go()
        if m.role == "assistant":
            said: Json = {"role": "assistant", "content": m.text or None}
            if m.calls and native:
                said["tool_calls"] = [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.name, "arguments": json.dumps(c.arguments, ensure_ascii=False)},
                    }
                    for c in m.calls
                ]
            elif m.calls:
                said["content"] = "\n".join([m.text, *(_written(c) for c in m.calls)]).strip()
            if said["content"] is None and "tool_calls" not in said:
                said["content"] = "…"
            out.append(said)
        elif m.pictures and sees:
            out.append(
                {
                    "role": m.role,
                    "content": [
                        {"type": "text", "text": m.text or "See the picture."},
                        *({"type": "image_url", "image_url": {"url": _data_url(p)}} for p in m.pictures),
                    ],
                }
            )
        else:
            out.append({"role": m.role, "content": m.text})
    let_go()
    return out


def _as_ollama(messages: list[Message], sees: bool, native: bool) -> list[Json]:
    out: list[Json] = []
    for m in messages:
        if m.role == "assistant" and m.calls and native:
            out.append(
                {
                    "role": "assistant",
                    "content": m.text,
                    "tool_calls": [{"function": {"name": c.name, "arguments": c.arguments}} for c in m.calls],
                }
            )
            continue
        text = m.text
        if m.role == "assistant" and m.calls:
            text = "\n".join([m.text, *(_written(c) for c in m.calls)]).strip()
        role = "user" if m.role == "tool" and not native else m.role
        said: Json = {"role": role, "content": text}
        if m.pictures and sees:
            said["images"] = [base64.b64encode(p).decode() for p in m.pictures]
        out.append(said)
    return out


def _written(call: Call) -> str:
    return "```tool\n" + json.dumps({"tool": call.name, "arguments": call.arguments}, ensure_ascii=False) + "\n```"


def tools_in_words(tools: list[Tool]) -> str:
    """For models that have never heard of tools."""
    lines = [
        "You work by using tools. To use one, write exactly this and then stop:",
        '```tool\n{"tool": "name", "arguments": {…}}\n```',
        "You'll be told the result. The tools:",
    ]
    for t in tools:
        args = {k: v.get("description") or v.get("type", "") for k, v in t.parameters.get("properties", {}).items()}
        lines.append(f"- {t.name}: {t.description} Arguments: {json.dumps(args, ensure_ascii=False)}")
    return "\n".join(lines)


# ── Reading what comes back ───────────────────────────────────────────────────


def read_json(raw: str) -> Json:
    """Arguments as models really write them: fenced, with a trailing comma, or cut off."""
    text = re.sub(r"^```\w*\s*|\s*```$", "", without_thinking(raw).strip())
    if not text:
        return {}
    for tried in (text, re.sub(r",\s*([}\]])", r"\1", text), _closed(text)):
        try:
            value = json.loads(tried, strict=False)
        except ValueError:
            continue
        if isinstance(value, str):  # encoded twice
            return read_json(value)
        if isinstance(value, dict):
            return value
    start, end = text.find("{"), text.rfind("}")
    if 0 < start < end:
        return read_json(text[start : end + 1])
    raise ValueError("The arguments weren't valid JSON")


def _closed(text: str) -> str:
    """The same JSON with whatever was left open closed."""
    ends: list[str] = []
    quoted = escaped = False
    for char in text:
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = quoted
        elif char == '"':
            quoted = not quoted
        elif not quoted and char in "{[":
            ends.append("}" if char == "{" else "]")
        elif not quoted and char in "}]" and ends:
            ends.pop()
    return re.sub(r"[,:]\s*$", "", text + ('"' if quoted else "")) + "".join(reversed(ends))


def calls_in_text(text: str, known: set[str]) -> tuple[str, list[Call]]:
    """Tool calls somebody wrote out as words. Small models do this even when they have tools."""
    calls: list[Call] = []

    def take(raw: str) -> bool:
        try:
            value = read_json(raw)
        except ValueError:
            return False
        name = value.get("tool") or value.get("name") or value.get("function")
        if not isinstance(name, str) or name not in known:
            return False
        args = value.get("arguments", value.get("parameters", value.get("args")))
        if args is None:
            args = {k: v for k, v in value.items() if k not in ("tool", "name", "function")}
        if isinstance(args, str):
            args = read_json(args)
        calls.append(Call(f"said{len(calls)}", name, args if isinstance(args, dict) else {}))
        return True

    kept = _TOOL_TEXT.sub(lambda m: "" if take(m.group(1) or m.group(2)) else m.group(0), text)
    if not calls and text.strip().startswith("{") and take(text.strip()):
        kept = ""
    return kept.strip(), calls


def without_thinking(text: str) -> str:
    return _THINK.sub("", text).strip()


class _Quiet:
    """Lets words through as they come, but not what's inside <think>."""

    def __init__(self) -> None:
        self.kept, self.inside = "", False

    def feed(self, piece: str) -> list[tuple[Literal["text", "thinking"], str]]:
        self.kept += piece
        out: list[tuple[Literal["text", "thinking"], str]] = []
        while self.kept:
            tag = re.search(r"</think(?:ing)?>" if self.inside else r"<think(?:ing)?>", self.kept)
            kind: Literal["text", "thinking"] = "thinking" if self.inside else "text"
            if tag:
                if tag.start():
                    out.append((kind, self.kept[: tag.start()]))
                self.kept, self.inside = self.kept[tag.end() :], not self.inside
                continue
            # The start of a tag may still be on its way.
            cut = self.kept.rfind("<")
            safe = len(self.kept) if cut < 0 or len(self.kept) - cut > 12 else cut
            if safe:
                out.append((kind, self.kept[:safe]))
                self.kept = self.kept[safe:]
            break
        return out

    def rest(self) -> list[tuple[Literal["text", "thinking"], str]]:
        kept, self.kept = self.kept, ""
        return [("thinking" if self.inside else "text", kept)] if kept else []


# ── Asking ────────────────────────────────────────────────────────────────────


def _plain_error(status: int, body: str, model: Model) -> ModelError:
    who = model.who
    try:
        told = json.loads(body)
        inner = told.get("error", told) if isinstance(told, dict) else {}
        words = str(inner.get("message", inner)) if isinstance(inner, dict) else str(inner)
    except ValueError:
        words = body
    words = _SECRET.sub("…", re.sub(r"\s+", " ", words)).strip()[:240]
    if status in (401, 403):
        return ModelError(f"{who} didn't accept the key. Check it in Settings.")
    if re.search(r"exceeds?.{0,30}context|context (size|length|window)", words, re.IGNORECASE) and model.own:
        return ModelError(
            f"{who} was started with too little room for this. Start it with more, 32,768 tokens or above "
            f"(-c 32768 in llama.cpp). It said: {words}"
        )
    if status == 402:
        return ModelError(f"{who} says there isn't enough credit for this. Add credit there or choose a cheaper model.")
    if status == 404 and not re.search(r"tool|function", words, re.IGNORECASE):
        return ModelError(f"{who} doesn't have the model {model.name!r}. Choose another one.")
    if status == 429:
        return ModelError(
            f"{who} is asking us to slow down. Try again in a minute, or choose another model.", again=True
        )
    if status >= 500:
        return ModelError(f"{who} is having trouble right now. ({words})", again=True)
    return ModelError(f"{who} refused the request: {words}")


class LLM:
    """Holds one connection pool. Every request goes through `ask`."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(300, connect=20), transport=transport)
        self._no_tools: set[str] = set()
        self._no_effort: set[str] = set()
        self._no_json: set[str] = set()

    async def close(self) -> None:
        await self._client.aclose()

    async def ask(
        self,
        model: Model,
        messages: list[Message],
        tools: list[Tool] | None = None,
        *,
        most: int = 16_000,
        heard: Heard | None = None,
        effort: Literal["none", "low", "medium", "high"] = "low",
        as_json: bool = False,
    ) -> Reply:
        """One turn. Tries again when that could help, and never after words have been heard twice."""
        tries = 0
        while True:
            native = bool(tools) and model.tools and model.ident not in self._no_tools
            asked = list(messages)
            if tools and not native:
                asked.insert(1 if asked and asked[0].role == "system" else 0, Message("system", tools_in_words(tools)))
            started = False

            async def pass_on(kind: Literal["text", "thinking"], words: str) -> None:
                nonlocal started
                started = True
                if heard:
                    await heard(kind, words)

            try:
                speaks_ollama = model.provider == "ollama" or (model.own and model.kind == "ollama")
                turn = self._ollama if speaks_ollama else self._openai
                reply = await turn(model, asked, tools if native else None, most, pass_on, effort, as_json)
            except httpx.ConnectError:
                raise ModelError(self._unreachable(model)) from None
            except (httpx.TransportError, ModelError) as exc:
                words = str(exc)
                if isinstance(exc, ModelError) and exc.again and native and _TOOLS_OFF.search(words):
                    self._no_tools.add(model.ident)
                    continue
                if isinstance(exc, ModelError) and not exc.again:
                    if as_json and model.own and model.ident not in self._no_json and "response_format" in words:
                        self._no_json.add(model.ident)
                        continue
                    if native and re.search(r"tool|function", words, re.IGNORECASE):
                        self._no_tools.add(model.ident)
                        continue
                    if (effort != "none" or model.own) and re.search(
                        r"reasoning|think|effort|template", words, re.IGNORECASE
                    ):
                        if model.ident not in self._no_effort:
                            self._no_effort.add(model.ident)
                            continue
                    if "enough credit" in words and most > 4000:
                        most //= 2
                        continue
                    raise
                tries += 1
                if tries > 2 or started:
                    if isinstance(exc, ModelError):
                        raise
                    raise ModelError(f"The connection to {model.who} was lost.", again=True) from None
                await asyncio.sleep(1.5 * 3 ** (tries - 1))
                continue
            break

        reply.text = without_thinking(reply.text)
        if tools and not reply.calls:
            reply.text, reply.calls = calls_in_text(reply.text, {t.name for t in tools})
        if not reply.dollars:
            reply.dollars = reply.tokens_in * model.price_in + reply.tokens_out * model.price_out
        return reply

    @staticmethod
    def _unreachable(model: Model) -> str:
        if model.own:
            return f"{model.who} isn't answering at {model.base or config.ollama_base_url}. Start it, or choose another model."
        return f"{model.who} can't be reached. Check the internet connection."

    # OpenAI's shape, which OpenRouter, Anthropic and Gemini also speak

    async def _openai(
        self,
        model: Model,
        messages: list[Message],
        tools: list[Tool] | None,
        most: int,
        heard: Heard,
        effort: str,
        as_json: bool,
    ) -> Reply:
        if not model.key and not model.own:
            raise ModelError(f"There's no key for {model.who} yet. Add one in Settings.")
        body: Json = {
            "model": model.name,
            "messages": _as_openai(messages, model.sees, tools is not None),
            "stream": True,
            "stream_options": {"include_usage": True},
            ("max_completion_tokens" if model.provider == "openai" else "max_tokens"): most,
        }
        if tools:
            body["tools"] = [t.as_function() for t in tools]
        if as_json and model.provider != "anthropic" and model.ident not in self._no_json:
            body["response_format"] = {"type": "json_object"}
        if model.ident not in self._no_effort:
            if model.provider == "openrouter":
                body["reasoning"] = {"enabled": False} if effort == "none" else {"effort": effort}
            elif model.own:
                # llama.cpp, vLLM and SGLang hand this to the model's template. Small models think for minutes otherwise.
                body["chat_template_kwargs"] = {"enable_thinking": effort in ("medium", "high")}
            elif model.provider in ("openai", "gemini") and effort != "none":
                body["reasoning_effort"] = effort
        if model.own:
            body["temperature"] = 0.6
        headers = {"Authorization": f"Bearer {model.key}"} if model.key else {}
        if model.provider == "openrouter":
            body["usage"] = {"include": True}
            _cache_marks(body, model)
            headers["X-Title"] = "OpenStitch"

        reply, quiet, parts = Reply(), _Quiet(), dict[int, Json]()
        base = model.base or _BASES[model.provider]
        async for chunk in self._events(f"{base}/chat/completions", body, headers, model):
            if chunk.get("error"):
                error = chunk["error"]
                code = error.get("code") if isinstance(error, dict) else None
                raise _plain_error(code if isinstance(code, int) else 500, json.dumps(chunk), model)
            usage = chunk.get("usage") or {}
            if usage:
                reply.tokens_in = usage.get("prompt_tokens") or 0
                reply.tokens_out = usage.get("completion_tokens") or 0
                reply.dollars = float(usage.get("cost") or 0)
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                reply.stopped = choice.get("finish_reason") or reply.stopped
                thought = delta.get("reasoning") or delta.get("reasoning_content")
                if thought:
                    await heard("thinking", str(thought))
                if delta.get("content"):
                    reply.text += delta["content"]
                    for kind, words in quiet.feed(delta["content"]):
                        await heard(kind, words)
                for piece in delta.get("tool_calls") or []:
                    at = parts.setdefault(piece.get("index") or 0, {"id": "", "name": "", "arguments": ""})
                    told = piece.get("function") or {}
                    at["id"] = at["id"] or piece.get("id") or ""
                    at["name"] = at["name"] or told.get("name") or ""
                    given = told.get("arguments")
                    at["arguments"] += given if isinstance(given, str) else json.dumps(given) if given else ""
        for kind, words in quiet.rest():
            await heard(kind, words)
        for index, part in sorted(parts.items()):
            reply.calls.append(_call(part["id"] or f"call{index}", part["name"], part["arguments"], reply.stopped))
        return reply

    async def _ollama(
        self,
        model: Model,
        messages: list[Message],
        tools: list[Tool] | None,
        most: int,
        heard: Heard,
        effort: str,
        as_json: bool,
    ) -> Reply:
        body: Json = {
            "model": model.name,
            "messages": _as_ollama(messages, model.sees, tools is not None),
            "stream": True,
            "options": {"num_ctx": min(model.window, 32_768), "num_predict": most, "temperature": 0.6},
        }
        if tools:
            body["tools"] = [t.as_function() for t in tools]
        if as_json:
            body["format"] = "json"
        if model.ident not in self._no_effort:
            body["think"] = effort in ("medium", "high")
        reply, quiet = Reply(), _Quiet()
        base = (model.base or config.ollama_base_url).rstrip("/")
        headers = {"Authorization": f"Bearer {model.key}"} if model.key else {}
        async for chunk in self._events(f"{base}/api/chat", body, headers, model):
            if chunk.get("error"):
                raise _plain_error(400, json.dumps(chunk), model)
            said = chunk.get("message") or {}
            if said.get("thinking"):
                await heard("thinking", said["thinking"])
            if said.get("content"):
                reply.text += said["content"]
                for kind, words in quiet.feed(said["content"]):
                    await heard(kind, words)
            for call in said.get("tool_calls") or []:
                told = call.get("function") or {}
                given = told.get("arguments")
                raw = given if isinstance(given, str) else json.dumps(given or {})
                reply.calls.append(_call(f"call{len(reply.calls)}", told.get("name", ""), raw, ""))
            if chunk.get("done"):
                reply.stopped = chunk.get("done_reason") or "stop"
                reply.tokens_in = chunk.get("prompt_eval_count") or 0
                reply.tokens_out = chunk.get("eval_count") or 0
        for kind, words in quiet.rest():
            await heard(kind, words)
        return reply

    async def _events(self, url: str, body: Json, headers: Mapping[str, str], model: Model) -> AsyncIterator[Json]:
        # A long request can take a small computer many minutes to read before it says a word.
        wait = httpx.Timeout(1800 if model.own else 300, connect=20)
        async with self._client.stream("POST", url, json=body, headers=headers, timeout=wait) as answer:
            if answer.status_code != 200:
                raise _plain_error(answer.status_code, (await answer.aread()).decode(errors="replace"), model)
            async for line in answer.aiter_lines():
                line = line.removeprefix("data:").strip()
                if not line or line[0] != "{":
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    continue


def _call(ident: str, name: str, raw: str, stopped: str) -> Call:
    try:
        if stopped == "length":
            raise ValueError("You ran out of room in the middle of this. Do it in smaller pieces")
        return Call(ident, name, read_json(raw))
    except ValueError as exc:
        return Call(ident, name, {}, str(exc))


def _cache_marks(body: Json, model: Model) -> None:
    """Anthropic only remembers what it's told to. The instructions never change, so remember those."""
    if not model.name.startswith("anthropic/"):
        return
    marked = 0
    for message in body["messages"]:
        if message["role"] == "system" and isinstance(message["content"], str) and marked < 2:
            message["content"] = [{"type": "text", "text": message["content"], "cache_control": {"type": "ephemeral"}}]
            marked += 1
    # And everything up to the newest message, so a long run doesn't pay for its past every turn.
    for message in reversed(body["messages"]):
        if message["role"] in ("user", "tool") and isinstance(message["content"], str):
            message["content"] = [{"type": "text", "text": message["content"], "cache_control": {"type": "ephemeral"}}]
            break


llm = LLM()
