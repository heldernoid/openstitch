"""Guides: short, about judgement, and never in the way of the project's own design."""

from __future__ import annotations

import re
from pathlib import Path

import aiosqlite
import pytest
import yaml

from src.db import seed
from src.db.database import Database

FILES = sorted((Path(__file__).parent.parent / "src" / "skills").glob("*.yaml"))


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_every_guide_is_complete_and_short(file: Path) -> None:
    guide = yaml.safe_load(file.read_text())
    assert guide["id"] == f"skill-{file.stem}"
    assert guide["name"] and guide["description"]
    assert 400 < len(guide["instructions"]) < 2500


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.stem)
def test_guides_leave_colours_to_the_design(file: Path) -> None:
    assert not re.search(r"#[0-9a-fA-F]{6}\b|\b(?:bg|text)-(?:slate|gray|blue|indigo)-", file.read_text())


async def _ids(conn: aiosqlite.Connection) -> set[str]:
    async with conn.execute("SELECT id FROM skills") as cur:
        return {r[0] async for r in cur}


async def test_a_restart_keeps_peoples_own_guides(tmp_path: Path) -> None:
    db = Database(str(tmp_path / "s.db"))
    await db.initialize()
    try:
        await seed.seed_skills(db.conn)
        for ident in ("my-own", "skill-long-gone"):
            await db.conn.execute(
                "INSERT INTO skills (id, name, created_at) VALUES (?, 'x', '2026-01-01')",
                (ident,),
            )
        await db.conn.execute("UPDATE skills SET is_active = 0 WHERE id = 'skill-forms'")
        await seed.seed_skills(db.conn)
        ids = await _ids(db.conn)
        assert "my-own" in ids and "skill-long-gone" not in ids and len(ids) == len(FILES) + 1
        async with db.conn.execute("SELECT is_active FROM skills WHERE id = 'skill-forms'") as cur:
            row = await cur.fetchone()
        assert row is not None and row[0] == 0
    finally:
        await db.close()
