"""Talking to models: every provider's habits end up as the same Reply."""

from __future__ import annotations

import pytest

from src.agent.llm import LLM, Message, Model, ModelError, Tool, calls_in_text, read_json, without_thinking

from .conftest import Actor, call

BIG = Model("openrouter/test/big", key="k")
TOOLS = [Tool("draw", "Draws", {"type": "object", "properties": {"name": {"type": "string"}}})]
ASK = [Message("system", "Be brief."), Message("user", "Hello")]


async def test_text_arrives_in_pieces_and_whole() -> None:
    heard: list[str] = []

    async def listen(kind: str, words: str) -> None:
        heard.append(words)

    reply = await LLM(Actor(lambda _: "A long enough answer to come in more than one piece.")).ask(
        BIG, ASK, heard=listen
    )
    assert "".join(heard) == reply.text == "A long enough answer to come in more than one piece."
    assert len(heard) > 1
    assert reply.dollars == 0.01


async def test_calls_are_put_together_from_pieces() -> None:
    actor = Actor(lambda _: [call("draw", name="Home " * 30), call("draw", name="Map")])
    reply = await LLM(actor).ask(BIG, ASK, TOOLS)
    assert [c.name for c in reply.calls] == ["draw", "draw"]
    assert reply.calls[1].arguments == {"name": "Map"}


async def test_a_model_without_tools_is_asked_in_words() -> None:
    def script(body: dict) -> object:
        if body.get("tools"):
            return 404, "No endpoints found that support tool use"
        return '<tool_call>{"name": "draw", "arguments": {"name": "Home"}}</tool_call>'

    reply = await LLM(Actor(script)).ask(BIG, ASK, TOOLS)
    assert reply.calls[0].arguments == {"name": "Home"}


async def test_errors_are_said_plainly() -> None:
    with pytest.raises(ModelError) as wrong:
        await LLM(Actor(lambda _: (401, "invalid x-api-key sk-secret"))).ask(BIG, ASK)
    assert "key" in str(wrong.value).lower()
    assert "sk-secret" not in str(wrong.value)
    with pytest.raises(ModelError, match="no key"):
        await LLM(Actor(lambda _: "")).ask(Model("openai/gpt"), ASK)


async def test_pictures_go_only_to_models_that_see() -> None:
    actor = Actor(lambda _: "ok")
    asked = [Message("user", "What's this?", [b"\xff\xd8picture"])]
    await LLM(actor).ask(BIG, asked)
    await LLM(actor).ask(Model("openrouter/test/blind", key="k", sees=False), asked)
    assert "image_url" in str(actor.heard[0])
    assert "image_url" not in str(actor.heard[1])


@pytest.mark.parametrize(
    "raw",
    [
        '{"a": [1, 2]}',
        'Here you go:\n```json\n{"a": [1, 2]}\n```',
        '<think>hmm {"a": 0}</think>{"a": [1, 2]}',
        '{"a": [1, 2],}',
        '{"a": [1, 2]',
    ],
)
def test_json_is_read_however_it_comes(raw: str) -> None:
    assert read_json(raw) == {"a": [1, 2]}


def test_thinking_is_left_out() -> None:
    assert without_thinking("<think>secret</think>Answer") == "Answer"


def test_only_known_tools_are_taken_from_text() -> None:
    text, calls = calls_in_text('{"name": "rm", "arguments": {}}', {"draw"})
    assert not calls and "rm" in text
