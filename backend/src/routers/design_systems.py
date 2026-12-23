"""Looks from the kit and brand design systems, for the picker."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..agent import brands
from ..agent.kit import the_kit

router = APIRouter(prefix="/api")


@router.get("/looks")
async def list_looks() -> list[dict[str, Any]]:
    return the_kit().looks


@router.get("/design-systems")
async def list_design_systems() -> list[dict[str, Any]]:
    out = []
    for name, file in brands.all_designs().items():
        text = file.read_text(encoding="utf-8")
        out.append(
            {
                "name": name,
                "label": brands.label_of(name),
                "accent": brands.accent_of(text),
                "colors": brands.colors_of(text),
                "yours": file.parent.parent.name == "user",
            }
        )
    return out


@router.get("/design-systems/{name}")
async def get_design_system(name: str) -> dict[str, Any]:
    try:
        text = brands.read_design(name)
    except FileNotFoundError:
        raise HTTPException(404, f"Design system '{name}' not found") from None
    return {
        "name": name,
        "label": brands.label_of(name),
        "accent": brands.accent_of(text),
        "preview_colors": brands.colors_of(text),
        "content": text,
    }
