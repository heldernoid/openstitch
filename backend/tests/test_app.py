"""The screens as an app: stitched, tried in a real browser, and packed into one file."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from typing import Any

import pytest

from src.agent import app as prototype
from src.agent import page, stitch
from src.agent.desk import Desk
from src.agent.edits import NotFound
from src.agent.eyes import Eyes
from src.agent.kit import the_kit
from src.agent.web import web

Json = dict[str, Any]


async def fill(desk: Desk, **screens: str) -> Desk:
    async with desk.change("agent", "Drew") as change:
        for name, body in screens.items():
            await desk.put(change, name.replace("_", " "), f"<body>{body}</body>")
    return desk


# ── Stitching ─────────────────────────────────────────────────────────────────


def test_a_control_is_found_by_its_words() -> None:
    code = '<a href="#" class="btn"><span class="icon">add</span> New  trip</a><button aria-label="Save">x</button>'
    out = stitch.stitch(code, "new trip", {"goto": "Plan a trip"})
    assert '<a href="#" class="btn" data-goto="Plan a trip">' in out
    assert '<button aria-label="Save" data-press>' in stitch.stitch(out, "Save", {"press": ""})


def test_stitching_again_replaces_and_escapes() -> None:
    once = stitch.stitch("<button data-goto='A'>Go</button>", "Go", {"data-goto": 'B "and" C'})
    assert once == '<button data-goto="B &quot;and&quot; C">Go</button>'


def test_the_same_words_do_the_same() -> None:
    assert stitch.stitch("<button>Add</button><button>Add</button>", "Add", {"add": "bag"}).count('data-add="bag"') == 2


def test_forms_add_and_buttons_go() -> None:
    out = stitch.stitch("<form><input name=a><button>Send</button></form>", "Send", {"add": "notes", "goto": "Sent"})
    assert out.startswith('<form data-add="notes">') and '<button data-goto="Sent">' in out


def test_only_harmless_attributes_can_be_stitched() -> None:
    assert "onclick" not in stitch.stitch("<button>Go</button>", "Go", {"onclick": "x"}).replace("data-onclick", "")
    with pytest.raises(NotFound):
        stitch.stitch("<button>Go</button>", "Go", {"a b=": "x"})


def test_what_is_not_there_is_said_with_what_is() -> None:
    with pytest.raises(NotFound, match="'plan a trip'"):
        stitch.stitch("<a>Plan a trip</a>", "Plan trip now", {"goto": "X"})


async def test_a_control_in_a_shared_part_is_stitched_once_for_all(desk: Desk) -> None:
    async with desk.change("agent", "x") as change:
        await desk.set_part(change, "nav", "<nav><a>Trips</a></nav>")
    await fill(desk, Home="<!--part:nav--><h1>Hi</h1>", Trips="<!--part:nav--><h1>Trips</h1>")
    async with desk.change("agent", "x") as change:
        changed = await stitch.put_stitch(desk, change, desk.chosen[0], "Trips", {"goto": "Trips"})
    assert len(changed) == 2 and all('data-goto="Trips"' in s.code for s in desk.chosen)
    assert "data-goto" in desk.parts["nav"]


async def test_what_is_obvious_is_mended_and_the_rest_is_told(desk: Desk) -> None:
    await fill(desk, Home="<a>Trips</a><button>Hmm</button>", Trips="<h1>Trips</h1>")
    dead = [{"screen": "Home", "label": w, "why": "does nothing"} for w in ("Trips", "Hmm")]
    assert stitch.adrift(desk) == ["Trips"]
    async with desk.change("agent", "x") as change:
        left = await stitch.mend(desk, change, dead)
    assert [d["label"] for d in left] == ["Hmm"] and stitch.adrift(desk) == []


# ── In a real browser ─────────────────────────────────────────────────────────


@pytest.fixture
async def browser(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Eyes]:
    async def nothing(url: str) -> None:
        return None

    real = Eyes()
    if await real._open() is None:
        pytest.skip("There's no browser here")
    monkeypatch.setattr(web, "get", nothing)
    monkeypatch.setattr(prototype, "eyes", real)
    yield real
    await real.close()


SHOP = """<ul>
<li data-item><a data-goto="Print"><img data-field="photo" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">
<b data-field="name">Mar</b> <i data-field="price">€14,50</i></a></li>
<li data-item><a data-goto="Print"><b data-field="name">Sol</b> <i data-field="price">€1.200,00</i></a></li></ul>"""
PRINT = """<div data-item><h1 data-show="name">x</h1><p data-show="price">€0</p>
<button data-add="bag" data-say="Added">Add to bag</button></div><a data-goto="Bag">See bag</a><a data-goto="back">Back</a>"""
BAG = """<p data-empty="bag">Nothing yet</p><ul data-list="bag" data-start="empty"><li><b data-field="name"></b>
<i data-field="price"></i><button data-step="-1">Less</button><span data-field="qty">1</span><button data-step="1">More</button>
<button data-remove>Remove</button></li></ul><strong data-sum="bag:price">€0,00</strong>"""


async def test_a_shop_can_be_used(desk: Desk, browser: Eyes) -> None:
    await fill(desk, Shop=SHOP, Print=PRINT, Bag=BAG)
    got = await prototype.use(
        desk,
        [
            {"go": "Bag", "expect": "Nothing yet"},
            {"go": "Shop"},
            {"press": "Sol", "expect": "€1.200,00"},
            {"press": "Add to bag"},
            {"press": "Back"},
            {"press": "Mar"},
            {"press": "Add to bag"},
            {"press": "Add to bag"},
            {"press": "See bag", "expect": "€1.229,00"},
            {"press": "Remove", "expect": "€29,00"},
            {"press": "Less", "expect": "€14,50"},
            {"press": "Less", "expect": "Nothing yet"},
        ],
    )
    assert got and got["errors"] == [] and got["at"] == "Bag"
    assert not [t for t in got["told"] if "isn't there" in t or "nothing called" in t], got["told"]
    assert "it said “Added”" in got["told"][3]


async def test_lists_filters_tabs_and_tables(desk: Desk, browser: Eyes) -> None:
    trips = """<input type="search" data-search="trips" placeholder="Search"><div data-filters="trips" data-pick="many">
<button>Sea</button><button>12</button></div><b data-found="trips">3 trips</b><p data-none="trips" hidden>None</p>
<ul data-list="trips"><li data-tags="sea"><b data-field="name">Hållö</b></li><li data-tags="lake"><b data-field="name">Vänern 120</b></li>
<li data-tags="sea"><b data-field="name">Smögen</b></li></ul>
<form data-add="trips"><input name="name" placeholder="New"><button>Add</button></form>"""
    more = """<b data-count="trips">0</b><div data-tabs><button data-tab="a">One</button><button data-tab="b">Two</button></div>
<p data-panel="a">First</p><p data-panel="b" hidden>Second</p><button data-open="d">Ask</button><dialog id="d"><p>Sure?</p>
<button data-close>No</button></dialog><table><thead><tr><th>Name</th><th><button data-sort="rows:">Paid</button></th></tr></thead>
<tbody data-list="rows"><tr><td>B</td><td>€20</td></tr><tr><td>A</td><td>€3</td></tr></tbody></table>
<form data-add="rows"><input name="Name" placeholder="Who"><button>Row</button></form>"""
    await fill(desk, Trips=trips, More=more)
    one = await prototype.use(
        desk,
        [
            {"press": "Sea", "expect": "2 trips"},
            {"press": "12", "expect": "2 trips"},
            {"press": "Sea", "expect": "None"},
            {"press": "12", "expect": "3 trips"},
            {"type": "hål", "into": "Search", "expect": "1 trips"},
            {"type": "", "into": "Search"},
            {"type": "Marstrand", "into": "New"},
            {"press": "Add", "expect": "Marstrand"},
            {"go": "More", "expect": "4"},
            {"press": "Two", "expect": "Second"},
            {"press": "Ask", "expect": "Sure?"},
            {"press": "No"},
        ],
    )
    two = await prototype.use(
        desk, [{"go": "More"}, {"press": "Paid"}, {"type": "Cara", "into": "Who"}, {"press": "Row", "expect": "Cara"}]
    )
    assert one and two and not one["errors"] and not two["errors"]
    assert not [t for t in one["told"] + two["told"] if "isn't there" in t or "nothing called" in t], one["told"]


async def test_what_does_nothing_is_found(desk: Desk, browser: Eyes) -> None:
    script = "<script>function hi(){root.querySelector('p').textContent = 'hi'} root.querySelector('#s').onclick = hi</script>"
    await fill(
        desk,
        Home='<a data-goto="Nowhere">Lost</a><button>Dead</button><button data-open="gone">Gone</button>'
        '<button data-goto="">Empty</button><button data-add="nothing">Hidden list</button>',
        Good=f'<p>x</p><button id="s">Scripted</button><button onclick="hi()">Old way</button><a data-goto="home">Home</a>{script}',
        Bad="<p>x</p><script>oops()</script>",
        Form='<form id="f"><input required aria-label="Name"><button>Send it</button></form><button id="down">Lower</button>'
        "<script>root.querySelector('#f').onsubmit = (e) => { e.preventDefault(); app.say('Sent') };"
        "root.querySelector('#down').onclick = () => root.querySelector('#f').scrollIntoView({behavior: 'smooth'})</script>",
    )
    dead = {d["label"]: d["why"] for d in await prototype.check(desk) or []}
    assert set(dead) == {"Lost", "Dead", "Gone", "Empty", "Hidden list", "A script"}
    assert "Nowhere" in dead["Lost"] and dead["Dead"] == "does nothing"


_ENDLESS = "new MutationObserver(() => { root.querySelector('#n').textContent = 'x' }).observe(root, {childList: true, subtree: true})"


async def test_a_script_that_never_ends_is_named_not_waited_for(
    desk: Desk, browser: Eyes, monkeypatch: pytest.MonkeyPatch
) -> None:
    for limit in ("_STEP", "_PRESSING"):
        monkeypatch.setattr(f"src.agent.eyes.{limit}", 3)
    script = f"<script>{_ENDLESS}; root.querySelector('#go').onclick = () => root.querySelector('#n').textContent = 'y'</script>"
    await fill(
        desk, Home='<a data-goto="Cloth">Cloth</a>', Cloth=f'<p id="n">1</p><button id="go">More</button>{script}'
    )
    used = await prototype.use(desk, [{"press": "Cloth"}, {"press": "More"}, {"press": "Never reached"}])
    assert used and len(used["told"]) == 2 and "stopped answering at “More”, on Cloth" in used["told"][1]
    assert "MutationObserver" in used["errors"][0]
    [dead] = await prototype.check(desk) or []
    assert dead["screen"] == "Cloth" and "never finishes" in dead["why"]
    # And the browser is fine for whoever comes next.
    await fill(desk, Cloth="<p>x</p>")
    assert await prototype.check(desk) == []


async def test_a_screen_that_hangs_at_once_is_still_seen(browser: Eyes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.agent.eyes._LOADING", 4)
    words = "word " * 30
    look = await browser.look(
        f'<body><p>{words}</p><script type="screen"></script><script type="screen">x</script></body>'
    )
    assert look and not look.problems
    look = await browser.look(
        f"<body><p>{words}</p><script>for (const s of document.querySelectorAll('[type=screen]')) eval(s.text)</script>"
        '<script type="screen">for (;;) {}</script><script>eval(document.querySelector("[type=screen]")?.text || "")</script></body>'
    )
    assert look and look.picture and "never finishes" in look.problems[0].text


async def test_every_block_works_by_itself(desk: Desk, browser: Eyes) -> None:
    kit = the_kit()
    screens = {}
    for block in kit.blocks.values():
        body, trouble = kit.expand(kit.write(block.name, block.sample))
        assert not trouble
        screens[block.name] = re.sub(r'data-goto="(?!start|back|")[^"]+"', 'data-goto="start"', body)
    names = list(screens)

    async def some(part: list[str]) -> list[Json]:
        other = Desk(desk.conn, desk.folder, "p")
        for name in part:
            code = page.assemble(f"<body>{screens[name]}</body>", desk.design, {}, name)
            screen = prototype_screen(name, code)
            other.screens[name] = screen
        return await prototype.check(other) or []

    found = await asyncio.gather(*(some(names[i::3]) for i in range(3)))
    dead = [d for part in found for d in part if "which no screen shows" not in d["why"]]
    assert not dead, prototype.summary(dead)


def prototype_screen(name: str, code: str) -> Any:
    from src.agent.desk import Screen

    return Screen(name, "p", name, "desktop", code=code, created_at="2026-01-01")


# ── Packing ───────────────────────────────────────────────────────────────────


async def test_the_packed_file_needs_nothing(desk: Desk, seen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from PIL import Image

    photo = io.BytesIO()
    Image.new("RGB", (2000, 1000), "#336699").save(photo, "JPEG")
    sheet = (
        "/* cyrillic */ @font-face {font-family:'X';font-weight:400;src:url(https://fonts.gstatic.com/c.woff2) "
        "format('woff2');unicode-range:U+0400-045F;}\n/* latin */ @font-face {font-family:'X';font-weight:400;"
        "src:url(https://fonts.gstatic.com/l.woff2) format('woff2');unicode-range:U+0000-00FF;}\n"
        "@font-face {font-family:'X';font-weight:700;src:url(https://fonts.gstatic.com/l.woff2) format('woff2');"
        "unicode-range:U+0000-00FF;}"
    )
    asked = []

    async def get(url: str) -> tuple[str, bytes] | None:
        asked.append(url)
        if "css2" in url:
            return "text/css", sheet.encode()
        return ("font/woff2", b"font") if url.endswith("woff2") else ("image/jpeg", photo.getvalue())

    monkeypatch.setattr(web, "get", get)
    await fill(
        desk,
        Home='<h1>Hi</h1><span class="icon">sailing</span><img src="https://upload.wikimedia.org/a.jpg" alt="A">'
        '<a data-goto="Trips">Trips</a>',
        Trips='<a data-goto="back">Back</a><img src="https://upload.wikimedia.org/a.jpg" alt="A">',
    )
    code, missing = await prototype.pack(desk)
    assert missing == [] and not re.search(r"(?:src|href)=\"https?:|url\(https?:|tailwindcss\.com", code)
    assert code.count("data:image/webp") == 2 and "font-weight: 400 700" in code
    assert not any("c.woff2" in u for u in asked) and any("icon_names=" in u and "sailing" in u for u in asked)


async def test_packing_says_what_it_could_not_get(desk: Desk, seen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    async def nothing(url: str) -> None:
        return None

    monkeypatch.setattr(web, "get", nothing)
    await fill(desk, Home='<img src="https://upload.wikimedia.org/a.jpg" alt="A">')
    code, missing = await prototype.pack(desk)
    assert "1 of the photos" in missing and "https://upload.wikimedia.org/a.jpg" in code
