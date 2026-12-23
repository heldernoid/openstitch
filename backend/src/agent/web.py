"""The few things a design takes from the web: Tailwind, fonts, icons and photos. Each is fetched once and kept."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from urllib.parse import urlparse

import httpx
import structlog

from ..config import config

logger: structlog.BoundLogger = structlog.get_logger()

HOSTS = {
    "cdn.tailwindcss.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "images.unsplash.com",
    "upload.wikimedia.org",
    "thumb.wikimedia.org",
}
# Google sends the small font format only to browsers that know it.
_BROWSER = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36"
_AGENT = "OpenStitch/1 (open-source design tool)"


def allowed(url: str) -> bool:
    return url.startswith("https://") and urlparse(url).hostname in HOSTS


async def _stay(request: httpx.Request) -> None:
    # Runs for redirects too, so an address on the list can't lead to one that isn't.
    if not allowed(str(request.url)):
        raise httpx.UnsupportedProtocol("That address isn't on the list", request=request)


class Web:
    def __init__(self) -> None:
        self._going: dict[str, asyncio.Task[tuple[str, bytes] | None]] = {}
        self._photos = asyncio.Semaphore(4)

    def _place(self, url: str) -> Path:
        return Path(config.db_path).parent / "web" / hashlib.sha256(url.encode()).hexdigest()[:32]

    async def get(self, url: str) -> tuple[str, bytes] | None:
        """What's at an address and what kind of thing it is, or None when it can't be had."""
        if not allowed(url):
            return None
        kept = self._place(url)
        if kept.exists():
            kind, _, body = (await asyncio.to_thread(kept.read_bytes)).partition(b"\n")
            return kind.decode(), body
        # Two screens often ask for the same thing at the same moment.
        task = self._going.get(url)
        if task is None or task.get_loop() is not asyncio.get_running_loop():
            task = asyncio.create_task(self._fetch(url, kept))
            self._going[url] = task
            task.add_done_callback(lambda _: self._going.pop(url, None))
        return await asyncio.shield(task)

    async def _fetch(self, url: str, kept: Path) -> tuple[str, bytes] | None:
        photo = "wikimedia" in url or "unsplash" in url
        async with httpx.AsyncClient(
            timeout=20,
            follow_redirects=True,
            headers={"User-Agent": _AGENT if photo else _BROWSER},
            event_hooks={"request": [_stay]},
        ) as client:
            for wait in (0, 1, 3):
                await asyncio.sleep(wait)
                try:
                    if photo:
                        async with self._photos:
                            answer = await client.get(url)
                    else:
                        answer = await client.get(url)
                except httpx.UnsupportedProtocol:
                    break
                except httpx.HTTPError:
                    continue
                if answer.status_code == 200:
                    kind = answer.headers.get("content-type", "application/octet-stream")
                    kept.parent.mkdir(parents=True, exist_ok=True)
                    part = kept.with_suffix(".part")
                    await asyncio.to_thread(part.write_bytes, kind.encode() + b"\n" + answer.content)
                    part.replace(kept)
                    return kind, answer.content
                if answer.status_code not in (429, 500, 502, 503):
                    break
        logger.info("web.missing", host=urlparse(url).hostname)
        return None


web = Web()
