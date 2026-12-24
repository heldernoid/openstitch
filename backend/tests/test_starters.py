"""Starters: finished projects that open as somebody's own, and work."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

import pytest
from PIL import Image

from src.agent import app as prototype
from src.agent import page, starters
from src.agent.desk import Desk
from src.agent.eyes import Eyes
from src.agent.web import web

NAMES = [s["id"] for s in starters.all_starters()]


@pytest.fixture
async def browser(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Eyes]:
    async def nothing(url: str) -> None:
        return None

    real = Eyes()
    if await real._open() is None:
        pytest.skip("There's no browser here")
    monkeypatch.setattr(web, "get", nothing)
    monkeypatch.setattr(prototype, "eyes", real)
    yield real
    await real.close()


def test_there_are_some_and_a_picture_of_every_screen() -> None:
    assert len(NAMES) >= 8
    for s in starters.all_starters():
        assert s["about"] and s["shots"]
        for i in range(s["screens"]):
            path = starters.picture(s["id"], i)
            assert path and Image.open(path).width >= 390


@pytest.mark.parametrize("name", ["../kit", "..", "nothing", ""])
def test_a_name_from_outside_is_only_looked_up(name: str) -> None:
    assert starters.picture(name, 0) is None


@pytest.mark.parametrize("name", NAMES)
async def test_it_opens_as_your_own_and_everything_works(desk: Desk, browser: Eyes, name: str) -> None:
    assert await starters.begin(desk, name)
    told = next(s for s in starters.all_starters() if s["id"] == name)
    assert desk.name == told["name"] and len(desk.chosen) == told["screens"]
    assert all((desk.folder / "shots" / s.shot).exists() and s.height for s in desk.chosen)
    assert not desk.dead_links()
    # Nothing in it may lead to the computer it was made on.
    assert not re.search(r"localhost|127\.0\.0\.1|/api/", "".join(page.body_text(s.code) for s in desk.chosen))
    assert await prototype.check(desk) == []


async def test_one_that_is_not_there(desk: Desk) -> None:
    assert not await starters.begin(desk, "nothing")
    assert desk.name == "Kobbe"
