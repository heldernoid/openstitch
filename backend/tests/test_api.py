"""What people do by hand, and what strangers can't."""

from __future__ import annotations

import io
import zipfile
from typing import Any

from .conftest import App
from .test_runs import an_app


def made(app: App) -> tuple[str, dict[str, Any]]:
    app.plays(an_app)
    project = app.project()
    app.runs(project, "Kayak routes")
    return project, app.get(project)


def test_changes_by_hand_are_signed_and_undone(app: App) -> None:
    project, before = made(app)
    app.client.put(
        f"/api/projects/{project}/design", json={"change": {"colors": {"primary": "#aa3311"}}, "what": "Red"}
    )
    assert app.get(project)["design"]["colors"]["primary"] == "#aa3311"
    history = app.client.get(f"/api/projects/{project}/history").json()
    assert "you" in str(history) and "agent" in str(history)
    app.client.post(f"/api/projects/{project}/undo")
    assert app.get(project)["design"] == before["design"]


def test_a_nonsense_design_is_refused_with_words(app: App) -> None:
    project, _ = made(app)
    answer = app.client.put(
        f"/api/projects/{project}/design", json={"change": {"colors": {"primary": "url(x)"}}, "what": ""}
    )
    assert answer.status_code == 422


def test_export_is_one_file_that_works(app: App) -> None:
    project, _ = made(app)
    answer = app.client.get(f"/api/projects/{project}/export")
    assert answer.headers["content-disposition"].endswith('.html"')
    assert answer.text.count("<template data-screen=") == 2 and "window.openstitch" in answer.text
    assert "fonts" in answer.headers["x-missing"]
    assert "<template" in app.client.get(f"/api/projects/{project}/app").text


def test_the_files_link_to_each_other(app: App) -> None:
    project, _ = made(app)
    answer = app.client.get(f"/api/projects/{project}/export/files")
    pack = zipfile.ZipFile(io.BytesIO(answer.content))
    names = pack.namelist()
    assert any(n.endswith(".html") for n in names) and any("DESIGN" in n for n in names)
    pages = [pack.read(n).decode() for n in names if n.endswith(".html")]
    assert any('href="trips.html"' in p for p in pages)


def test_pictures_come_in_and_other_things_do_not(app: App) -> None:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (30, 30), "red").save(out, "PNG")
    good = app.client.post("/api/files", content=out.getvalue(), headers={"content-type": "image/png"})
    assert good.status_code == 201
    assert app.client.get(f"/api/files/{good.json()['name']}").status_code == 200
    for rare in ("TIFF", "BMP", "PPM"):
        # Pillow could, but its rare formats are where its security holes are.
        out = io.BytesIO()
        Image.new("RGB", (30, 30), "red").save(out, rare)
        assert app.client.post("/api/files", content=out.getvalue()).status_code == 415
    bad = app.client.post("/api/files", content=b"<svg onload=alert(1)>", headers={"content-type": "image/png"})
    assert bad.status_code in (400, 415, 422)


def test_files_outside_the_folder_stay_there(app: App) -> None:
    for path in ("/api/shots/..%2f..%2ftest.db", "/api/files/..%2ftest.db", "/api/design-systems/..%2f..%2fbackend"):
        assert app.client.get(path).status_code in (400, 404, 422), path


def test_other_websites_cannot_listen_in(app: App) -> None:
    import pytest
    from starlette.websockets import WebSocketDisconnect

    app.plays(an_app)
    run = app.start(app.project(), "Kayaks")
    with (
        pytest.raises(WebSocketDisconnect),
        app.client.websocket_connect(f"/ws/runs/{run}", headers={"origin": "https://evil.example"}) as ws,
    ):
        ws.receive_json()
    answer = app.client.get("/api/projects", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in answer.headers


def test_keys_are_never_given_back(app: App) -> None:
    app.client.put("/api/settings/openai_api_key", json={"value": "sk-abcdefghijklmnop"})
    assert "abcdefghijklmnop" not in app.client.get("/api/settings").text


def test_the_library_can_be_browsed(app: App) -> None:
    kit = app.client.get("/api/kit").json()
    assert len(kit) > 80
    page = app.client.get(f"/api/kit/{kit[10]['name']}?look=capulana").text
    assert page.startswith("<!DOCTYPE html>")
    assert len(app.client.get("/api/looks").json()) > 30


def test_unknown_things_are_not_found(app: App) -> None:
    assert app.client.get("/api/projects/nope").status_code == 404
    project = app.project()
    assert app.client.get(f"/api/projects/{project}/screens/nope").status_code == 404
    assert app.client.post("/api/runs/nope/stop").status_code in (204, 404)
