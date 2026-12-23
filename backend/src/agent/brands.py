"""Brand design systems on disk, one DESIGN.md per folder.

design-systems/third-party/<source>/<name>/DESIGN.md
design-systems/user/<name>/DESIGN.md
"""

from __future__ import annotations

import re
from pathlib import Path


def _home() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "design-systems").is_dir():
            return parent / "design-systems"
    return Path("/app/design-systems")


def all_designs() -> dict[str, Path]:
    home = _home()
    found: dict[str, Path] = {}
    for pattern in ("third-party/*/*/DESIGN.md", "*/DESIGN.md", "user/*/DESIGN.md"):
        for file in sorted(home.glob(pattern)):
            found[file.parent.name] = file
    return found


def read_design(name: str) -> str:
    file = all_designs().get(name)
    if file is None:
        raise FileNotFoundError(name)
    return file.read_text(encoding="utf-8")


def colors_of(text: str, most: int = 5) -> list[str]:
    return list(dict.fromkeys(c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b", text)))[:most]


def accent_of(text: str) -> str:
    for word in ("primary", "accent", "brand"):
        found = re.search(rf"(?i)\b{word}\b[^\n#]*?(#[0-9a-fA-F]{{6}})\b", text)
        if found:
            return found.group(1).lower()
    return next(iter(colors_of(text, 1)), "#888888")


def label_of(name: str) -> str:
    return name.replace(".app", "").replace(".", " ").replace("-", " ").title()
