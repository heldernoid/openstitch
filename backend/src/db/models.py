"""Dataclass models mirroring SQLite tables. No Pydantic."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Skill:
    id: str
    name: str
    description: str
    instructions: str
    examples: str
    parameters: str  # JSON array of {key, label, type, default_value}
    param_values: str  # JSON object {key: value}
    category: str
    scope: str
    project_id: str | None
    is_active: bool
    sort_order: int
    created_at: str
