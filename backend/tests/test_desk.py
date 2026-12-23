"""The desk: everything can be undone, and everything says who did it."""

from __future__ import annotations

from src.agent.design import Design
from src.agent.desk import Desk


async def _two(desk: Desk) -> None:
    async with desk.change("agent", "Draw two screens") as change:
        await desk.restyle(change, Design())
        await desk.set_part(change, "nav", '<nav><a data-goto="Home">Home</a></nav>')
        await desk.put(change, "Home", '<body><!--part:nav--><a data-goto="Trips">Trips</a></body>')
        await desk.put(change, "Trips", "<body><!--part:nav--><h1>Trips</h1></body>")


async def test_one_change_is_undone_as_one(desk: Desk) -> None:
    await _two(desk)
    assert [s.name for s in desk.chosen] == ["Home", "Trips"]
    assert await desk.undo()
    assert desk.chosen == [] and desk.parts == {}
    assert await desk.undo(redo=True)
    assert [s.name for s in desk.chosen] == ["Home", "Trips"] and "nav" in desk.parts
    assert await desk.undo(redo=True) is None


async def test_undo_reaches_a_restarted_app(desk: Desk) -> None:
    await _two(desk)
    async with desk.change("you", "Other colours") as change:
        await desk.restyle(change, desk.design.changed({"colors": {"primary": "#123456"}}))
    again = await Desk(desk.conn, desk.folder, desk.id).load()
    assert again is not None and again.design.colors["primary"] == "#123456"
    await again.undo()
    assert again.design.colors["primary"] == Design().colors["primary"]
    assert len(again.chosen) == 2


async def test_a_new_change_forgets_what_was_undone(desk: Desk) -> None:
    await _two(desk)
    await desk.undo()
    async with desk.change("you", "Something else") as change:
        await desk.put(change, "Map", "<body>map</body>")
    assert await desk.undo(redo=True) is None


async def test_renaming_takes_links_and_shared_parts_along(desk: Desk) -> None:
    await _two(desk)
    async with desk.change("you", "Rename") as change:
        home = desk.find("Home")
        assert home
        await desk.rename(change, home, "Today")
    assert desk.dead_links() == {}
    assert all('data-goto="Today"' in s.code for s in desk.chosen)
    await desk.undo()
    assert desk.dead_links() == {} and desk.find_exact("Home")


async def test_links_to_nowhere_are_noticed(desk: Desk) -> None:
    await _two(desk)
    async with desk.change("you", "Remove") as change:
        trips = desk.find("Trips")
        assert trips
        await desk.remove(change, trips)
    assert desk.dead_links() == {"Trips": ["Home"]}


async def test_keeping_a_take_replaces_the_screen(desk: Desk) -> None:
    await _two(desk)
    home = desk.find("Home")
    assert home
    async with desk.change("agent", "Takes") as change:
        take = await desk.put(change, "Home, bolder", "<body>bold</body>", take_of=home.id)
        await desk.put(change, "Home, quieter", "<body>quiet</body>", take_of=home.id)
    assert len(desk.chosen) == 2 and len(desk.screens) == 4
    async with desk.change("you", "Keep") as change:
        await desk.keep_take(change, take)
    assert len(desk.screens) == 2
    kept = desk.find_exact("Home")
    assert kept and "bold" in kept.code


async def test_older_versions_are_signed_and_come_back(desk: Desk) -> None:
    await _two(desk)
    home = desk.find("Home")
    assert home
    async with desk.change("you", "By hand") as change:
        await desk.put(change, "Home", "<body>mine</body>")
    versions = await desk.versions(home)
    assert [v["author"] for v in versions] == ["you", "agent"]
    async with desk.change("you", "Go back") as change:
        await desk.bring_back(change, home, versions[-1]["id"])
    now = desk.find("Home")
    assert now and "mine" not in now.code


async def test_a_failed_change_is_not_half_kept(desk: Desk) -> None:
    await _two(desk)
    before = await desk.history()
    try:
        async with desk.change("agent", "Breaks") as change:
            await desk.put(change, "Home", "<body>Broken off</body>")
            raise RuntimeError
    except RuntimeError:
        pass
    after = await desk.history()
    if after != before:  # what was drawn stays, and can be undone
        await desk.undo()
    home = desk.find("Home")
    assert home and "Broken off" not in home.code


async def test_screens_stay_in_the_order_they_were_planned(desk: Desk) -> None:
    async with desk.change("agent", "Drew") as change:
        for name in ("Evenings", "Find"):
            await desk.put(change, name, "<body><h1>x</h1></body>")
    await desk.in_order(["Find", "Evenings", "Never drawn"])
    assert [s.name for s in desk.chosen] == ["Find", "Evenings"] and desk.first and desk.first.name == "Find"


async def test_old_screens_keep_their_look_until_there_is_a_design(desk: Desk) -> None:
    from src.agent.app import whole

    old = (
        '<!DOCTYPE html><html><head><script src="https://cdn.tailwindcss.com"></script>'
        "<script>tailwind.config={theme:{extend:{colors:{brandy:'#6c2bd9'}}}}</script></head>"
        '<body class="p-8"><h1 class="text-brandy">Old</h1></body></html>'
    )
    async with desk.change("you", "Before the agent") as change:
        home = await desk.put(change, "Home", "<body>Home</body>")
    home.code = old
    assert "brandy:'#6c2bd9'" in whole(desk) and "brandy:'#6c2bd9'" in desk.describe()["head"]
    async with desk.change("you", "Words") as change:
        await desk.put(change, "Home", old.replace(">Old<", ">New<"), ident=home.id)
        await desk.put(change, "Prices", "<body>Prices</body>")
    codes = [s.code for s in desk.screens.values()]
    assert all(c.count("brandy:'#6c2bd9'") == 1 for c in codes) and ">New<" in codes[0]
    async with desk.change("agent", "A look") as change:
        await desk.restyle(change, Design())
    assert not any("brandy:'" in s.code for s in desk.screens.values())
