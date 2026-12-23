"""Eyes: opens a drawn screen in a real browser, takes its picture and measures it."""

from __future__ import annotations

import asyncio
import io
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
from PIL import Image
from playwright.async_api import Browser, Page, Playwright, Route, async_playwright

from .page import DEVICES
from .web import web

logger: structlog.BoundLogger = structlog.get_logger()

_PRESS_JS = (Path(__file__).parent / "press.js").read_text()
_USE_JS = (Path(__file__).parent / "use.js").read_text()
_LOOK_JS = (Path(__file__).parent / "look.js").read_text()

# Bars pinned to the bottom of the window belong at the bottom of the whole picture.
_SETTLE = """() => {
  const tall = Math.max(document.body.scrollHeight, innerHeight)
  document.body.style.position = 'relative'
  document.body.style.minHeight = tall + 'px'
  for (const el of document.body.querySelectorAll('*')) {
    if (getComputedStyle(el).position !== 'fixed') continue
    const r = el.getBoundingClientRect()
    if (!r.height || r.height > innerHeight * 0.6 || Math.abs(r.bottom - innerHeight) > 40) continue
    document.body.append(el)
    Object.assign(el.style, { position: 'absolute', top: 'auto', bottom: (innerHeight - r.bottom) + 'px' })
  }
}"""

# A drawn page is untrusted. These are the only places it can reach.
_TALLEST = 6000
_FOR_MODEL = 1500  # longest side of one picture sent to a model


@dataclass
class Problem:
    kind: str
    text: str
    where: str = ""

    def line(self) -> str:
        return f"[{self.kind}] {self.text}" + (f" At {self.where}" if self.where else "")


@dataclass
class Look:
    picture: bytes  # JPEG of the whole page
    width: int
    height: int
    problems: list[Problem] = field(default_factory=list)

    def for_model(self) -> list[bytes]:
        """The page in pieces a model can still read, top first."""
        image = Image.open(io.BytesIO(self.picture)).convert("RGB")
        w, h = image.size
        tall = int(w * (1.25 if w >= 700 else 2.3))
        out: list[bytes] = []
        for top in range(0, h, tall):
            if len(out) == 3 or (out and h - top < 80):
                break
            piece = image.crop((0, top, w, min(h, top + tall)))
            piece.thumbnail((_FOR_MODEL, _FOR_MODEL))
            buffer = io.BytesIO()
            piece.save(buffer, "JPEG", quality=78)
            out.append(buffer.getvalue())
        return out


class Eyes:
    """One browser for the whole app, opened the first time somebody looks."""

    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._lock = asyncio.Lock()
        self._room = asyncio.Semaphore(3)
        self.why_not: str | None = None

    async def _open(self) -> Browser | None:
        async with self._lock:
            if self._browser and self._browser.is_connected():
                return self._browser
            if self.why_not:
                return None
            try:
                self._playwright = self._playwright or await async_playwright().start()
            except Exception as exc:
                self.why_not = str(exc)[:200]
                return None
            for channel in (None, "chrome", "msedge"):
                try:
                    self._browser = await self._playwright.chromium.launch(channel=channel)
                    logger.info("eyes.open", browser=channel or "chromium")
                    return self._browser
                except Exception as exc:
                    last = str(exc).splitlines()[0][:200]
            self.why_not = last
            logger.warning("eyes.missing", reason=last)
            return None

    async def can_see(self) -> bool:
        return await self._open() is not None

    async def _gate(self, route: Route) -> None:
        url = route.request.url
        if url.startswith(("data:", "blob:", "about:")):
            await route.continue_()
            return
        try:
            got = await web.get(url)
            if got is None:
                await route.abort()
            else:
                await route.fulfill(
                    status=200, headers={"content-type": got[0], "access-control-allow-origin": "*"}, body=got[1]
                )
        except Exception:
            # The page was closed while this was on its way.
            pass

    async def look(self, html: str, device: str = "desktop") -> Look | None:
        """The page as a person would see it, or None when there's no browser here."""
        browser = await self._open()
        if browser is None:
            return None
        width, height = DEVICES.get(device, DEVICES["desktop"])
        async with self._room:
            context = await browser.new_context(
                viewport={"width": width, "height": height},
                reduced_motion="reduce",
                service_workers="block",
                accept_downloads=False,
            )
            try:
                page = await context.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:160]))
                await context.route("**/*", self._gate)
                await self._load(page, html)
                seen = await page.evaluate(_LOOK_JS)
                full = min(max(int(seen["height"]), height), _TALLEST)
                await page.evaluate(_SETTLE)
                picture = await page.screenshot(
                    type="jpeg",
                    quality=82,
                    full_page=True,
                    animations="disabled",
                    clip={"x": 0, "y": 0, "width": width, "height": full},
                )
            finally:
                await context.close()
        problems = [Problem(**p) for p in seen["problems"]]
        problems += [Problem("script", f"A script on the page failed: {e}") for e in errors[:3]]
        if seen["words"] < 20:
            problems.insert(0, Problem("empty", "There is almost nothing on the page."))
        return Look(picture, width, full, problems)

    # ── The whole app ─────────────────────────────────────────────────────────

    @asynccontextmanager
    async def _app(self, html: str, device: str) -> AsyncIterator[Page | None]:
        browser = await self._open()
        if browser is None:
            yield None
            return
        width, height = DEVICES.get(device, DEVICES["desktop"])
        async with self._room:
            context = await browser.new_context(
                viewport={"width": width, "height": height},
                reduced_motion="reduce",
                service_workers="block",
                accept_downloads=False,
            )
            try:
                page = await context.new_page()
                await context.route("**/*", self._gate)
                await self._load(page, html)
                yield page
            finally:
                await context.close()

    async def styles(self, html: str) -> str:
        """The CSS Tailwind made for a page, so the page can do without Tailwind."""
        async with self._app(html, "desktop") as page:
            if page is None:
                return ""
            return str(
                await page.evaluate(
                    "() => [...document.querySelectorAll('style')].map(s => s.textContent)"
                    ".find(t => t.includes('tailwindcss v') && t.length > 4000) || ''"
                )
            )

    async def press_everything(self, html: str, device: str) -> list[dict[str, Any]] | None:
        async with self._app(html, device) as page:
            if page is None:
                return None
            return list(await page.evaluate(_PRESS_JS))

    async def use(self, html: str, steps: list[dict[str, Any]], device: str) -> dict[str, Any] | None:
        async with self._app(html, device) as page:
            if page is None:
                return None
            told: list[str] = []
            for step in steps[:12]:
                told.append(str(await page.evaluate(_USE_JS, step)))
            errors = await page.evaluate("() => window.openstitch.errors")
            picture = await page.screenshot(type="jpeg", quality=80, animations="disabled")
            return {
                "told": told,
                "errors": errors,
                "at": await page.evaluate("() => openstitch.at"),
                "picture": picture,
            }

    async def _load(self, page: Page, html: str) -> None:
        await page.set_content(html, wait_until="domcontentloaded", timeout=20000)
        try:
            await page.wait_for_load_state("networkidle", timeout=7000)
        except Exception:
            pass
        await page.evaluate(
            "() => Promise.race([document.fonts.ready.then(() => 1), new Promise(r => setTimeout(r, 2500))])"
        )
        await page.wait_for_timeout(150)

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self._browser = self._playwright = None


eyes = Eyes()
