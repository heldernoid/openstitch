"""Finished projects to begin with: opened as somebody's own copy, without a model.

Each is a folder in assets/kit/starters with the project as JSON and a picture of every screen.
To make one from a project you're happy with:

    uv run python -m src.agent.starters <project id> <folder name> "What it is, in one line"
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import aiosqlite

from . import page
from .design import Design
from .desk import Desk
from .kit import kit_home

Json = dict[str, Any]


def starters_home() -> Path:
    return kit_home() / "starters"


def _read(name: str) -> Json | None:
    # The name comes from an address, so it's only ever looked up, never joined as it is.
    folder = next((f for f in starters_home().glob("*") if f.name == name), None)
    file = folder / "project.json" if folder else None
    return json.loads(file.read_text()) if file and file.exists() else None


def picture(name: str, number: int) -> Path | None:
    path = starters_home() / name / f"{number}.jpg"
    return path if _read(name) and path.exists() else None


def all_starters() -> list[Json]:
    out = []
    for folder in sorted(starters_home().glob("*")):
        told = _read(folder.name)
        if told is None:
            continue
        shown = 3 if told["device"] == "phone" else 1
        out.append(
            {
                "id": folder.name,
                "name": told["name"],
                "about": told["about"],
                "device": told["device"],
                "colors": told["design"]["colors"],
                "screens": len(told["screens"]),
                "shots": [f"/api/starters/{folder.name}/{i}.jpg" for i in range(min(shown, len(told["screens"])))],
                "order": told.get("order", 99),
            }
        )
    return sorted(out, key=lambda s: s.pop("order"))


async def begin(desk: Desk, name: str) -> bool:
    """Puts a starter on an empty desk."""
    told = _read(name)
    if told is None:
        return False
    async with desk.change("agent", f"Drew {told['name']}") as change:
        await desk.call_it(change, told["name"])
        await desk.restyle(change, Design.model_validate(told["design"]))
        for part, code in told["parts"].items():
            await desk.set_part(change, part, code)
        for s in told["screens"]:
            await desk.put(change, s["name"], s["body"], device=s["device"])
    shots = desk.folder / "shots"
    shots.mkdir(parents=True, exist_ok=True)
    for i, (s, screen) in enumerate(zip(told["screens"], list(desk.screens.values()), strict=True)):
        source = picture(name, i)
        if source:
            shot = f"{screen.id}-starter.jpg"
            await asyncio.to_thread(shutil.copyfile, source, shots / shot)
            screen.shot, screen.height = shot, s["height"]
            await desk._write_screen(screen)
    await desk.conn.commit()
    return True


async def keep(db: Path, project_id: str, name: str, about: str, order: int = 99) -> Path:
    """Makes a starter of a project."""
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError("Use small letters, numbers and dashes for the folder's name")
    async with aiosqlite.connect(db) as conn:
        conn.row_factory = aiosqlite.Row
        desk = await Desk(conn, db.parent, project_id).load()
    if desk is None or not desk.has_design:
        raise ValueError("There's no such project, or it has no design yet")
    folder = starters_home() / name
    folder.mkdir(parents=True, exist_ok=True)
    # Where the app starts, then the way the menu has them.
    menu = [desk.first.name.lower()] if desk.first else []
    menu += [n.lower() for code in desk.parts.values() for n in page.gotos(code)]
    screens = sorted(desk.chosen, key=lambda s: menu.index(s.name.lower()) if s.name.lower() in menu else len(menu))
    for i, s in enumerate(screens):
        shutil.copyfile(desk.folder / "shots" / s.shot, folder / f"{i}.jpg")
    told = {
        "name": desk.name,
        "about": about,
        "order": order,
        "device": desk.device,
        "design": desk.design.model_dump(),
        "parts": desk.parts,
        "screens": [
            {"name": s.name, "device": s.device, "height": s.height, "body": page.body_text(s.code)} for s in screens
        ],
    }
    (folder / "project.json").write_text(json.dumps(told, ensure_ascii=False, indent=1) + "\n")
    return folder


if __name__ == "__main__":
    from ..config import config

    project, folder, line, *place = sys.argv[1:]
    print(asyncio.run(keep(Path(config.db_path), project, folder, line, int(place[0]) if place else 99)))
