"""The agent's browser only gets what's on the list, also when an address on the list points elsewhere."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from src.agent import web as module
from src.agent.web import Web


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    seen: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path == "/":
            return httpx.Response(302, headers={"location": "/3.4.17"})
        if request.url.path == "/away":
            return httpx.Response(302, headers={"location": "https://192.168.1.1/admin"})
        return httpx.Response(200, headers={"content-type": "text/javascript"}, content=b"ok")

    real = httpx.AsyncClient
    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(answer), **k))
    monkeypatch.setattr(Web, "_place", lambda self, url: tmp_path / str(abs(hash(url))))
    return seen


async def test_a_redirect_on_the_list_is_followed(asked: list[str]) -> None:
    assert await Web().get("https://cdn.tailwindcss.com/") == ("text/javascript", b"ok")


async def test_a_redirect_off_the_list_is_not(asked: list[str]) -> None:
    assert await Web().get("https://cdn.tailwindcss.com/away") is None
    assert asked == ["https://cdn.tailwindcss.com/away"]


async def test_other_addresses_are_never_asked(asked: list[str]) -> None:
    assert await Web().get("http://cdn.tailwindcss.com/") is None
    assert await Web().get("https://example.com/") is None
    assert asked == []
