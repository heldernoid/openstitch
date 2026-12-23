"""Photos are chosen for what they show, not for a colour they happen to share."""

from __future__ import annotations

import pytest

from src.agent.kit import kit_home
from src.agent.photos import Photos


@pytest.mark.parametrize(
    ("words", "shows"),
    [
        ("yellow patterned fabric", "fabric"),
        ("handmade bowl", "ceramic"),
        ("fresh bread loaves", "bread"),
        ("sushi plate", "sushi"),
    ],
)
def test_the_subject_decides(words: str, shows: str) -> None:
    photo = Photos(kit_home() / "photos.yaml").on_shelf(words, set(), 0.2)
    assert photo is not None and shows in photo.words


def test_a_colour_alone_is_no_match() -> None:
    assert Photos(kit_home() / "photos.yaml").on_shelf("yellow zeppelin", set(), 0.2) is None


@pytest.mark.parametrize("words", ["old stone fortress", "twin beds pink room", "soldering iron in stand"])
def test_something_else_is_worse_than_nothing(words: str) -> None:
    assert Photos(kit_home() / "photos.yaml").on_shelf(words, set(), 0.2) is None
