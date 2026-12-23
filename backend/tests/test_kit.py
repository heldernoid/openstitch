"""The kit: every piece can be drawn, from its own example and from bad input."""

from __future__ import annotations

import json
import re

import pytest

from src.agent.design import Design
from src.agent.kit import collapse, kit_home, the_kit

KIT = the_kit()


@pytest.mark.parametrize("name", KIT.blocks)
def test_every_block_draws_its_example(name: str) -> None:
    block = KIT.blocks[name]
    code, trouble = KIT.expand(f'<kit-block name="{name}">{json.dumps(block.sample)}</kit-block>')
    assert not trouble
    assert "{{" not in code and "<kit-" not in code
    assert len(re.sub(r"<[^>]+>", "", code).strip()) > 0 or "<svg" in code
    icons = re.findall(r'class="[^"]*\bicon\b[^"]*"[^>]*>([^<]+)<', code)
    assert all(i.strip() in KIT.icons for i in icons), [i for i in icons if i.strip() not in KIT.icons]


@pytest.mark.parametrize("name", KIT.blocks)
def test_every_block_survives_missing_and_odd_words(name: str) -> None:
    for words in ({}, {"title": None, "items": "not a list"}, {k: None for k in KIT.blocks[name].sample}):
        code, _ = KIT.expand(f'<kit-block name="{name}">{json.dumps(words)}</kit-block>')
        assert "None" not in code and "{{" not in code


def test_words_cannot_become_code() -> None:
    words = json.dumps({"title": "<script>alert(1)</script>"})
    code, _ = KIT.expand(f'<kit-block name="page-title">{words}</kit-block>')
    shown = re.sub(r"<!--.*?-->", "", code, flags=re.DOTALL)
    assert "<script>" not in shown and "&lt;script&gt;" in shown


def test_drawing_twice_changes_nothing() -> None:
    code, _ = KIT.expand('<kit-chart type="bar" values="3,5,2" labels="a,b,c"></kit-chart>')
    assert KIT.expand(code)[0] == code
    assert "<kit-chart" in collapse(code)


def test_looks_and_recipes_fit_the_kit() -> None:
    assert len(KIT.looks) >= 30 and len(KIT.recipes) >= 30
    for look in KIT.looks:
        Design.model_validate(look["design"])
        assert look["for"] and look["name"]
    for recipe in KIT.recipes:
        for screen in recipe["screens"]:
            assert set(screen["blocks"]) <= set(KIT.blocks), recipe["id"]


def test_drawings_are_plain_and_themed() -> None:
    drawings = list((kit_home() / "art").glob("*.svg"))
    assert len(drawings) >= 25
    for file in drawings:
        code = file.read_text()
        assert "<script" not in code and "http" not in code.replace("http://www.w3.org", "")
        assert "var(--c-" in code


@pytest.mark.parametrize(
    ("asked", "found"),
    [
        ("home", "home"),
        ("shopping-cart", "shopping_cart"),
        ("circle-help", "help"),
        ("piggy-bank", "savings"),
        ("receipt_long_outlined", "receipt_long"),
        ("qwertyuiop", "circle"),
    ],
)
def test_icons_are_found_by_other_names(asked: str, found: str) -> None:
    assert KIT.icon(asked) == found
