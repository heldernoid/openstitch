"""Projects and everything a person can do to one by hand. The agent does it through the same desk."""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field, ValidationError

from ..agent import app as prototype
from ..agent import page, photos, starters
from ..agent.desk import Desk, Screen, now
from ..agent.kit import collapse, the_kit
from ..agent.studio import Studio

router = APIRouter(prefix="/api")

Json = dict[str, Any]


def the_studio(request: Request) -> Studio:
    studio: Studio = request.app.state.studio
    return studio


AStudio = Annotated[Studio, Depends(the_studio)]


async def the_desk(project_id: str, studio: AStudio) -> Desk:
    desk = await studio.desks.get(project_id)
    if desk is None:
        raise HTTPException(404, "Project not found")
    return desk


ADesk = Annotated[Desk, Depends(the_desk)]


def _screen(desk: Desk, screen_id: str) -> Screen:
    screen = desk.screens.get(screen_id)
    if screen is None:
        raise HTTPException(404, "Screen not found")
    return screen


# ── Projects ──────────────────────────────────────────────────────────────────


class NewProject(BaseModel):
    name: str = "New Project"
    device: Literal["desktop", "tablet", "phone"] = "desktop"


class ProjectChange(BaseModel):
    name: str | None = Field(default=None, max_length=60)


@router.get("/projects")
async def list_projects(studio: AStudio) -> list[Json]:
    async with studio.conn.execute(
        "SELECT p.id, p.name, p.device, p.design_json, p.created_at, p.updated_at, p.spent,"
        " (SELECT COUNT(*) FROM screens s WHERE s.project_id = p.id AND s.take_of IS NULL) AS screens"
        " FROM projects p ORDER BY p.updated_at DESC"
    ) as cur:
        projects = [dict(r) async for r in cur]
    for p in projects:
        async with studio.conn.execute(
            "SELECT shot, thumbnail_data_url, device FROM screens WHERE project_id = ? AND take_of IS NULL"
            " AND (shot != '' OR thumbnail_data_url IS NOT NULL) ORDER BY created_at LIMIT 3",
            (p["id"],),
        ) as cur:
            p["shots"] = [
                {"src": f"/api/shots/{r['shot']}" if r["shot"] else r["thumbnail_data_url"], "device": r["device"]}
                async for r in cur
            ]
        design = json.loads(p.pop("design_json") or "null")
        p["colors"] = design["colors"] if design else None
        p["running"] = studio.runs.live(p["id"]) is not None
    return projects


@router.post("/projects", status_code=201)
async def create_project(body: NewProject, studio: AStudio) -> Json:
    ident = str(uuid.uuid4())
    await studio.conn.execute(
        "INSERT INTO projects (id, name, device, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (ident, body.name[:60], body.device, now(), now()),
    )
    await studio.conn.commit()
    desk = await studio.desks.get(ident)
    assert desk is not None
    return desk.describe()


@router.get("/starters")
async def list_starters() -> list[Json]:
    return starters.all_starters()


@router.get("/starters/{name}/{number}.jpg")
async def starter_picture(name: str, number: int) -> FileResponse:
    path = starters.picture(name, number)
    if path is None:
        raise HTTPException(404, "No such picture")
    return FileResponse(path)


@router.post("/starters/{name}", status_code=201)
async def open_starter(name: str, studio: AStudio) -> Json:
    starter = next((s for s in starters.all_starters() if s["id"] == name), None)
    if starter is None:
        raise HTTPException(404, "There's no such starter")
    made = await create_project(NewProject(name=starter["name"], device=starter["device"]), studio)
    desk = await studio.desks.get(made["id"])
    assert desk is not None
    await starters.begin(desk, name)
    return desk.describe()


@router.get("/projects/{project_id}")
async def get_project(desk: ADesk) -> Json:
    return desk.describe()


@router.patch("/projects/{project_id}")
async def change_project(body: ProjectChange, desk: ADesk) -> Json:
    if body.name:
        async with desk.change("you", f"Named it {body.name}") as change:
            await desk.call_it(change, body.name)
    return desk.describe()


@router.delete("/projects/{project_id}", status_code=204)
async def delete_project(project_id: str, desk: ADesk, studio: AStudio) -> None:
    live = studio.runs.live(project_id)
    if live:
        await studio.runs.stop(live.id)
    await studio.conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    await studio.conn.commit()
    studio.desks.close(project_id)
    for shot in (studio.folder / "shots").glob("*.jpg"):
        if shot.name.split("-", 1)[0] in desk.screens:
            shot.unlink(missing_ok=True)


# ── Going back ────────────────────────────────────────────────────────────────


@router.get("/projects/{project_id}/history")
async def get_history(desk: ADesk) -> Json:
    return await desk.history()


@router.post("/projects/{project_id}/undo")
async def undo(desk: ADesk, studio: AStudio, redo: bool = False) -> Json:
    if studio.runs.live(desk.id):
        raise HTTPException(409, "The agent is still working. Stop it first, or wait until it's done.")
    done = await desk.undo(redo)
    return {"done": done, "project": desk.describe(), "history": await desk.history()}


# ── Design and shared parts ───────────────────────────────────────────────────


class DesignChange(BaseModel):
    change: Json
    what: str = "Changed the design"


@router.put("/projects/{project_id}/design")
async def change_design(body: DesignChange, desk: ADesk) -> Json:
    try:
        design = desk.design.changed(body.change)
    except ValidationError as exc:
        raise HTTPException(422, "; ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())) from None
    async with desk.change("you", body.what[:120]) as change:
        moved = await desk.restyle(change, design)
    return {**desk.describe(), "moved": moved}


class PartChange(BaseModel):
    code: str


@router.put("/projects/{project_id}/parts/{name}")
async def change_part(name: str, body: PartChange, desk: ADesk, studio: AStudio) -> Json:
    if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
        raise HTTPException(422, "A part's name is small letters, numbers and dashes")
    code, trouble = the_kit().expand(body.code)
    code = await studio.photos.fill(code, desk.parts.get(name, ""))
    async with desk.change("you", f"Changed the {name}") as change:
        await desk.set_part(change, name, code)
    return {**desk.describe(), "trouble": trouble}


# ── Screens ───────────────────────────────────────────────────────────────────


class ScreenChange(BaseModel):
    name: str | None = None
    code: str | None = None
    note: str = "Edited by hand"


class Spots(BaseModel):
    spots: dict[str, tuple[float, float]]


@router.put("/projects/{project_id}/spots", status_code=204)
async def place_screens(body: Spots, desk: ADesk) -> None:
    await desk.place(body.spots)


@router.get("/projects/{project_id}/screens/{screen_id}")
async def get_screen(screen_id: str, desk: ADesk) -> Json:
    screen = _screen(desk, screen_id)
    return {**desk.as_json(screen), "short": collapse(page.body_text(screen.code)) if screen.ours else screen.code}


@router.patch("/projects/{project_id}/screens/{screen_id}")
async def change_screen(screen_id: str, body: ScreenChange, desk: ADesk, studio: AStudio) -> Json:
    screen = _screen(desk, screen_id)
    trouble: list[str] = []
    if body.name and body.name != screen.name:
        async with desk.change("you", f"Renamed {screen.name}") as change:
            try:
                await desk.rename(change, screen, body.name)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from None
    if body.code is not None:
        if not screen.ours:
            raise HTTPException(409, "This is an older screen. Ask the agent to draw it again first.")
        code, trouble = the_kit().expand(body.code)
        code = await studio.photos.fill(code, screen.code)
        async with desk.change("you", f"{body.note[:80]}: {screen.name}") as change:
            await desk.put(change, screen.name, code, ident=screen.id, note=body.note)
        await _look(studio, desk, screen)
    return {**desk.as_json(screen), "trouble": trouble}


async def _look(studio: Studio, desk: Desk, screen: Screen) -> None:
    from ..agent.eyes import eyes

    seen = await eyes.look(screen.code, screen.device)
    if seen:
        await desk.seen(screen, seen)


@router.post("/projects/{project_id}/screens/{screen_id}/look")
async def look_again(screen_id: str, desk: ADesk, studio: AStudio) -> Json:
    screen = _screen(desk, screen_id)
    if screen.ours:
        await _look(studio, desk, screen)
    return desk.as_json(screen)


@router.delete("/projects/{project_id}/screens/{screen_id}")
async def delete_screen(screen_id: str, desk: ADesk) -> Json:
    screen = _screen(desk, screen_id)
    async with desk.change("you", f"Removed {screen.name}") as change:
        await desk.remove(change, screen)
    return desk.describe()


@router.post("/projects/{project_id}/screens/{screen_id}/keep")
async def keep_take(screen_id: str, desk: ADesk) -> Json:
    take = _screen(desk, screen_id)
    async with desk.change("you", f"Kept “{take.name}”") as change:
        try:
            await desk.keep_take(change, take)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
    return desk.describe()


@router.get("/projects/{project_id}/screens/{screen_id}/versions")
async def get_versions(screen_id: str, desk: ADesk) -> list[Json]:
    return await desk.versions(_screen(desk, screen_id))


@router.post("/projects/{project_id}/screens/{screen_id}/versions/{version_id}")
async def bring_back(screen_id: str, version_id: str, desk: ADesk, studio: AStudio) -> Json:
    screen = _screen(desk, screen_id)
    async with desk.change("you", f"Went back to an earlier {screen.name}") as change:
        try:
            await desk.bring_back(change, screen, version_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from None
    await _look(studio, desk, screen)
    return desk.as_json(screen)


# ── Files ─────────────────────────────────────────────────────────────────────


@router.get("/shots/{name}")
async def get_shot(name: str, studio: AStudio) -> FileResponse:
    if not re.fullmatch(r"[\w-]+\.jpg", name) or not (studio.folder / "shots" / name).exists():
        raise HTTPException(404, "No such picture")
    # The name changes whenever the picture does.
    return FileResponse(
        studio.folder / "shots" / name, headers={"Cache-Control": "public, max-age=31536000, immutable"}
    )


@router.post("/files", status_code=201)
async def attach(studio: AStudio, request: Request) -> Json:
    """The body is the picture itself."""
    data = b""
    async for piece in request.stream():
        data += piece
        if len(data) > 12 * 1024 * 1024:
            raise HTTPException(413, "That picture is over 12 MB. Try a smaller one.")
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(415, "That isn't a picture I can read. PNG, JPEG and WebP work.") from None
    if image.mode != "RGB":
        flat = Image.new("RGB", image.size, "white")
        flat.paste(image, mask=image.convert("RGBA").getchannel("A"))
        image = flat
    image.thumbnail((1600, 1600))
    name = f"{uuid.uuid4().hex}.jpg"
    (studio.folder / "files").mkdir(parents=True, exist_ok=True)
    image.save(studio.folder / "files" / name, "JPEG", quality=88)
    return {"name": name, "width": image.width, "height": image.height}


@router.get("/files/{name}")
async def get_file(name: str, studio: AStudio) -> FileResponse:
    if not re.fullmatch(r"[\w-]+\.jpg", name) or not (studio.folder / "files" / name).exists():
        raise HTTPException(404, "No such file")
    return FileResponse(studio.folder / "files" / name)


# ── Taking it with you ────────────────────────────────────────────────────────


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "screen"


@router.get("/projects/{project_id}/app", response_class=HTMLResponse)
async def play(desk: ADesk, start: str = "") -> HTMLResponse:
    """The screens as one app that works. This is what play mode shows."""
    # Whatever a model wrote in there runs, but never as part of OpenStitch.
    return HTMLResponse(
        prototype.whole(desk, start),
        headers={"Content-Security-Policy": "sandbox allow-scripts allow-forms allow-popups allow-modals"},
    )


@router.get("/projects/{project_id}/dead")
async def dead(desk: ADesk) -> list[Json]:
    """What can be pressed and does nothing."""
    return [{"screen": d["screen"], "label": d["label"], "why": d["why"]} for d in await prototype.check(desk) or []]


@router.get("/projects/{project_id}/export")
async def export(desk: ADesk) -> Response:
    """The whole app as one HTML file that needs nothing else, not even a connection."""
    code, missing = await prototype.pack(desk)
    return Response(
        code,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{_slug(desk.name)}.html"',
            # So the page can say what still needs a connection.
            "X-Missing": quote("; ".join(missing)),
        },
    )


@router.get("/projects/{project_id}/export/files")
async def export_files(desk: ADesk) -> Response:
    """The screens as files that link to each other, with the design as tokens and the photo credits."""
    screens = desk.chosen
    files: dict[str, str] = {}
    for s in screens:
        name = _slug(s.name)
        while name in files:
            name += "-2"
        files[name] = s.id
    by_name = {desk.screens[i].name.lower(): f"{n}.html" for n, i in files.items()}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
        for i, (name, ident) in enumerate(files.items()):
            code = (
                page.as_site(desk.screens[ident].code, by_name)
                if desk.screens[ident].ours
                else desk.screens[ident].code
            )
            pack.writestr(f"{name}.html", code)
            if i == 0 and name != "index":
                pack.writestr("index.html", code)
        pack.writestr("design.json", desk.design.model_dump_json(indent=2))
        pack.writestr(
            "design.css",
            ":root {\n" + "".join(f"  {k}: {v};\n" for k, v in page.design_vars(desk.design).items()) + "}\n",
        )
        pack.writestr("DESIGN.md", page.design_doc(desk.design, desk.name))
        credits = {c["page"]: c for s in screens for c in photos.credits(s.code)}
        if credits:
            pack.writestr(
                "PHOTO-CREDITS.md",
                "# Photos\n\n" + "".join(f"- {c['credit']}: {c['page']}\n" for c in credits.values()),
            )
    return Response(
        out.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{_slug(desk.name)}.zip"'},
    )


@router.get("/kit/{name}", response_class=HTMLResponse)
async def show_block(name: str, studio: AStudio, look: str = "") -> str:
    """One kit block by itself, for browsing the kit."""
    from ..agent.design import Design

    kit = the_kit()
    block = kit.blocks.get(name)
    if block is None:
        raise HTTPException(404, "There's no such block")
    chosen = kit.look(look)
    design = Design.model_validate(chosen["design"]) if chosen else Design()
    body, _ = kit.expand(f"<body>{kit.write(name, block.sample)}</body>")
    return page.assemble(await studio.photos.fill(body), design, {}, name)


@router.get("/kit")
async def list_kit() -> list[Json]:
    return [{"name": b.name, "group": b.group, "use": b.use, "device": b.device} for b in the_kit().blocks.values()]
