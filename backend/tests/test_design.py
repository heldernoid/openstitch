"""The design: colours that can be read, whatever was asked for."""

from __future__ import annotations

import pytest

from src.agent.design import Design, contrast, derived, readable, tidy
from src.agent.kit import the_kit
from src.agent.page import as_site, assemble, body_of, design_vars, gotos, rename_goto

LOOKS = {str(x["id"]): x for x in the_kit().looks}


@pytest.mark.parametrize("ident", LOOKS)
def test_every_look_can_be_read_on_every_tone(ident: str) -> None:
    design, _ = readable(Design.model_validate(LOOKS[ident]["design"]))
    c, extra = design.colors, derived(design)
    for front, back in (
        (c["on-background"], c["background"]),
        (c["muted"], c["background"]),
        (c["muted"], c["surface-alt"]),
        (c["on-primary"], c["primary"]),
        (extra["brand-muted"], c["primary"]),
        (extra["brand-muted"], extra["brand-soft"]),
        (extra["ink-muted"], c["on-background"]),
        (extra["ink-muted"], extra["ink-soft"]),
        (extra["ink-primary"], c["on-background"]),
    ):
        assert contrast(front, back) >= 4.5, (ident, front, back)


def test_unreadable_colours_are_moved_just_enough() -> None:
    design, said = readable(Design().changed({"colors": {"muted": "#dddddd", "background": "#ffffff"}}))
    assert contrast(design.colors["muted"], "#ffffff") >= 4.5
    assert any("muted" in s for s in said)


def test_a_change_written_loosely_is_understood() -> None:
    change = tidy(
        {
            "colors": {"bg": "#102", "ink": "#ffffff", "brand": "#ffcc00", "nonsense!": "red"},
            "radius": 12,
            "case": "upper",
            "weight": "700",
            "buttons": "round",
        },
        Design(),
    )
    design = Design().changed(change)
    assert design.colors["background"] == "#110022"
    assert design.colors["primary"] == "#ffcc00"
    assert contrast(design.colors["on-primary"], "#ffcc00") >= 4.5
    assert contrast(design.colors["muted"], design.colors["background"]) >= 4.5
    assert (design.radius, design.case, design.weight, design.buttons) == ("12px", "uppercase", 700, "pill")


def test_restyling_needs_no_model() -> None:
    body = '<body><h1 class="text-primary">Hello</h1></body>'
    before = assemble(body, Design(), {}, "Home")
    after = assemble(before, Design().changed({"colors": {"primary": "#ab1234"}}), {}, "Home")
    assert design_vars(Design())["--c-primary"] in before
    assert "171 18 52" in after
    assert body_of(before) == body_of(after)


def test_links_follow_a_rename_and_an_export() -> None:
    code = assemble('<body><a href="#" data-goto="Trip log">Log</a></body>', Design(), {}, "Home")
    code = rename_goto(code, "Trip log", "Logbook")
    assert gotos(code) == ["Logbook"]
    assert 'href="logbook.html"' in as_site(code, {"logbook": "logbook.html"})


def test_side_navigation_stands_beside_the_page() -> None:
    parts = {"nav": "<aside>places</aside>"}
    code = assemble("<body><!--part:nav--><main>work</main></body>", Design(), parts, "Home")
    assert '<div class="lg:flex">' in code
    again = assemble(code, Design(), parts, "Home")
    assert again.count('<div class="lg:flex">') == 1


def test_only_one_place_is_where_you_are() -> None:
    nav = '<nav><a data-goto="Home">Home</a><a data-goto="Home">Help</a><a data-goto="Map">Map</a></nav>'
    code = assemble("<body><!--part:nav--></body>", Design(), {"nav": nav}, "Home")
    assert code.count('aria-current="page"') == 1
