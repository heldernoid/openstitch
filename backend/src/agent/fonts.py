"""Whether Google Fonts has a font. Asked once per name."""

from __future__ import annotations

import httpx

_known: dict[str, bool] = {}


async def exists(family: str) -> bool:
    if family not in _known:
        slug = family.strip().replace(" ", "+")
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                answer = await client.get(f"https://fonts.googleapis.com/css2?family={slug}:wght@400;700")
        except httpx.HTTPError:
            return True  # can't tell from here, so believe it
        _known[family] = answer.status_code != 400
    return _known[family]
