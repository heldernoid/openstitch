"""Whole runs through the API, with a scripted model."""

from __future__ import annotations

import json
import threading
from typing import Any

import pytest

from src.agent.eyes import Problem
from src.agent.kit import the_kit

from .conftest import SMALL, App, call, told, words_of

Json = dict[str, Any]
FILLER = "<p>Sheltered water between the islands, and a slipway that works at any tide.</p>" * 6
PAINTED = f"""<body class="bg-background"><!--part:nav--><main><h1>{{}}</h1>{FILLER}
<a href="#" data-goto="Trips">Trips</a></main></body>"""


def painter(body: Json) -> bool:
    return not body.get("tools")


def screens(*names: str) -> list[Json]:
    return [{"name": n, "brief": f"The {n} screen"} for n in names]


def kinds(events: list[Json]) -> list[str]:
    return [e["type"] for e in events]


def an_app(body: Json) -> Any:
    """A director that sets a design and a header, draws two screens, and finishes."""
    if painter(body):
        return PAINTED.format("Hello")
    turns = sum(m["role"] == "assistant" for m in body["messages"])
    return [
        [call("set_design", look="tide", product="Kobbe"), call("set_part", name="nav", html="<nav>Kobbe</nav>")],
        [call("draw_screens", screens=screens("Home", "Trips"))],
        [
            call(
                "finish",
                summary="Two screens.",
                guesses=[{"guess": "Blue", "instead": ["Make it red"]}],
                next=["Go on"],
            )
        ],
    ][min(turns, 2)]


def test_an_app_is_made_and_undone(app: App) -> None:
    app.plays(an_app)
    project = app.project()
    events = app.runs(project, "Kayak routes")
    assert kinds(events)[-2:] == ["done", "finished"]
    assert events[-1]["spent"] > 0
    made = app.get(project)
    assert made["name"] == "Kobbe"
    assert {s["name"] for s in made["screens"]} == {"Home", "Trips"}
    assert all("<nav>Kobbe</nav>" in s["code"] for s in made["screens"]) if "code" in made["screens"][0] else True
    app.client.post(f"/api/projects/{project}/undo")
    assert app.get(project)["screens"] == []


def test_somebody_joining_late_hears_it_all(app: App) -> None:
    app.plays(an_app)
    project = app.project()
    run = app.start(project, "Kayak routes")
    first = [e for e in app.watch(run) if "seq" in e]
    again = [e for e in app.watch(run) if "seq" in e]
    assert [e["seq"] for e in first] == [e["seq"] for e in again]


def test_problems_are_repaired_before_anybody_sees_them(app: App, seen: list[Any]) -> None:
    seen.append(lambda html: [Problem("contrast", "Hard to read", "At <p>")] if "too pale" in html else [])

    def script(body: Json) -> Any:
        if painter(body):
            if "SEARCH" in told(body):
                return "<<<<<<< SEARCH\ntoo pale\n=======\nclear\n>>>>>>> REPLACE"
            return f"<body><p>too pale</p>{FILLER}</body>"
        turns = sum(m["role"] == "assistant" for m in body["messages"])
        return (
            [call("set_design", look="tide"), call("draw_screens", screens=screens("Home"))]
            if not turns
            else [call("finish", summary="Done.")]
        )

    app.plays(script)
    project = app.project()
    events = app.runs(project, "One page")
    fixed = next(e for e in events if e["type"] == "fixed")
    assert fixed["before"] and fixed["after"] and "Hard to read" in fixed["what"][0]
    home = app.get(project)["screens"][0]
    code = app.client.get(f"/api/projects/{project}/screens/{home['id']}").json()["code"]
    assert "clear" in code and "too pale" not in code


def test_mistakes_with_tools_are_answered_not_fatal(app: App) -> None:
    def script(body: Json) -> Any:
        turns = sum(m["role"] == "assistant" for m in body["messages"])
        if turns == 0:
            return [call("edit_screen", screen="Nowhere", find="a", replace="b"), call("no_such_tool")]
        return [call("finish", summary="Nothing to do.")]

    actor = app.plays(script)
    events = app.runs(app.project(), "Change it")
    assert events[-1]["type"] == "finished"
    answers = [m["content"] for m in actor.heard[-1]["messages"] if m["role"] == "tool"]
    assert len(answers) == 2


def test_one_failed_screen_does_not_stop_the_others(app: App) -> None:
    def script(body: Json) -> Any:
        if painter(body):
            return (400, "bad") if "The Broken screen" in words_of(body) else PAINTED.format("Fine")
        turns = sum(m["role"] == "assistant" for m in body["messages"])
        return (
            [call("set_design", look="tide"), call("draw_screens", screens=screens("Broken", "Trips"))]
            if not turns
            else [call("finish", summary="x")]
        )

    app.plays(script)
    project = app.project()
    events = app.runs(project, "Two")
    assert "not_drawn" in kinds(events) and events[-1]["type"] == "finished"
    assert [s["name"] for s in app.get(project)["screens"]] == ["Trips"]


def test_it_waits_for_an_answer(app: App) -> None:
    def script(body: Json) -> Any:
        turns = sum(m["role"] == "assistant" for m in body["messages"])
        if not turns:
            return [call("ask", question="Phone or desktop?", options=["Phone", "Desktop"])]
        return [call("finish", summary=told(body))]

    app.plays(script)
    project = app.project()
    run = app.start(project, "An app")

    def answer(event: Json) -> None:
        if event["type"] == "question":
            app.client.post(f"/api/runs/{run}/say", json={"text": "", "choice": 0})

    events = app.watch(run, answer)
    assert "Phone" in next(e for e in events if e["type"] == "done")["text"]


def test_the_spending_limit_holds(app: App) -> None:
    app.client.put("/api/settings/spend_limit", json={"value": "0.02"})
    try:
        actor = app.plays(lambda _: [call("how_to", guide="Forms")])
        project = app.project()
        run = app.start(project, "Forever")

        def stop(event: Json) -> None:
            if event["type"] == "question":
                assert event["kind"] == "limit"
                app.client.post(f"/api/runs/{run}/say", json={"text": "", "choice": 1})

        events = app.watch(run, stop)
        assert "limit" in next(e for e in events if e["type"] == "done")["text"]
        assert len(actor.heard) <= 4
    finally:
        app.client.put("/api/settings/spend_limit", json={"value": "2"})


def test_stop_stops_and_keeps_what_was_drawn(app: App) -> None:
    waiting = threading.Event()

    async def forever() -> str:
        import asyncio

        waiting.set()
        await asyncio.sleep(60)
        return ""

    def script(body: Json) -> Any:
        if painter(body):
            return forever() if "The Slow screen" in words_of(body) else PAINTED.format("Quick")
        return [call("set_design", look="tide"), call("draw_screens", screens=screens("Trips", "Slow"))]

    app.plays(script)
    project = app.project()
    run = app.start(project, "Two")

    def stop(event: Json) -> None:
        if event["type"] == "screen":
            assert waiting.wait(5)
            app.client.post(f"/api/runs/{run}/stop")

    assert app.watch(run, stop)[-1]["type"] == "stopped"
    assert [s["name"] for s in app.get(project)["screens"]] == ["Trips"]


def test_a_missing_key_is_said_plainly(app: App) -> None:
    app.plays(lambda _: (401, "no auth"))
    events = app.runs(app.project(), "An app")
    assert events[-1]["type"] == "failed" and "key" in events[-1]["text"].lower()


def test_a_small_model_only_chooses_and_writes(app: App) -> None:
    kit = the_kit()

    def script(body: Json) -> str:
        words = told(body)
        if "Plans:" in words:
            return json.dumps({"product": "Xitique", "icon": "piggy-bank", "plan": "none", "look": "capulana"})
        for name, block in kit.blocks.items():
            if f"“{name}”" in words or f'"{name}"' in words:
                return json.dumps(block.sample)
        return "{}"

    app.plays(script)
    project = app.project(device="phone")
    events = app.runs(project, "Saving together with friends", model=SMALL)
    assert events[-1]["type"] == "finished", events[-1]
    made = app.get(project)
    assert made["name"] == "Xitique" and len(made["screens"]) >= 2
    assert not any(link["to"] is None for s in made["screens"] for link in s["links"])


def test_screens_arent_named_after_the_pieces_on_them(app: App) -> None:
    def script(body: Json) -> str:
        if "Plans:" not in told(body):
            return "{}"
        assert "phone-header" not in told(body)
        return json.dumps({"plan": "phone-order", "screens": [{"name": "Header"}, {"name": "Loaf"}, {"name": "Bag"}]})

    app.plays(script)
    project = app.project(device="phone")
    app.runs(project, "A bakery app, order ahead", model=SMALL)
    assert [s["name"] for s in app.get(project)["screens"]] == ["Today", "Loaf", "Order", "Ready"]


@pytest.mark.parametrize("nonsense", ["", "I can't do that.", "{", "[]"])
def test_a_confused_small_model_still_gives_screens(app: App, nonsense: str) -> None:
    app.plays(lambda _: nonsense)
    project = app.project(device="phone")
    events = app.runs(project, "Something", model=SMALL)
    assert events[-1]["type"] == "finished"
    assert len(app.get(project)["screens"]) >= 2


def test_dead_buttons_are_found_and_stitched_before_finishing(app: App, monkeypatch: Any) -> None:
    from src.agent.eyes import eyes

    async def press(html: str, device: str) -> list[Json]:
        return [
            {"screen": "Home", "label": w, "why": "does nothing"}
            for w in ("Hello",)
            if '<button data-goto="Trips">Hello' not in html
        ]

    monkeypatch.setattr(eyes, "press_everything", press)
    heard = []

    def script(body: Json) -> Any:
        if painter(body):
            return PAINTED.format("Hello").replace("</body>", "<button>Hello</button></body>")
        turns = sum(m["role"] == "assistant" for m in body["messages"])
        heard.append(words_of(body))
        return [
            [call("set_design", look="tide", product="Kobbe")],
            [call("draw_screens", screens=screens("Home", "Trips"))],
            [call("finish", summary="Done")],
            [call("stitch", stitches=[{"screen": "Home", "press": "Hello", "does": {"goto": "Trips"}}])],
            [call("finish", summary="Done")],
        ][turns]

    app.plays(script)
    events = app.runs(app.project(), "Kayak routes")
    assert "These do nothing yet" in heard[2]
    assert "it has to work first" in heard[3] and "Stitched 1 controls" in heard[4]
    assert [e for e in events if e["type"] == "stitched"][0]["what"] == ["Hello"]
    assert [e for e in events if e["type"] == "done"][0]["dead"] == []
