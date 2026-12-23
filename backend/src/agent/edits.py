"""Small changes to a drawing: find these words, put those there."""

from __future__ import annotations

import difflib
import re

_BLOCK = re.compile(r"<{5,9} ?SEARCH\s*\n(.*?)\n?={5,9}\s*\n(.*?)\n?>{5,9} ?REPLACE", re.DOTALL)


class NotFound(ValueError):
    pass


def swap(code: str, find: str, put: str, everywhere: bool = False) -> str:
    """One change. Forgives spacing, but never guesses which of two places was meant."""
    if not find.strip():
        raise NotFound("Say which text to find.")
    count = code.count(find)
    if count == 1 or (count and everywhere):
        return code.replace(find, put)
    if count > 1:
        raise NotFound(f"That text is there {count} times. Include more around it, so there's only one.")

    loose = re.compile(r"\s+".join(re.escape(word) for word in find.split()))
    found = loose.findall(code)
    if len(found) == 1 or (found and everywhere):
        return loose.sub(lambda _: put.strip(), code)
    if found:
        raise NotFound(f"That text is there {len(found)} times. Include more around it, so there's only one.")

    near = _nearest(code, find)
    raise NotFound("That text isn't there." + (f" The closest is:\n{near}" if near else ""))


def _nearest(code: str, find: str) -> str:
    lines = [line for line in code.splitlines() if line.strip()]
    first = max((line.strip() for line in find.splitlines()), key=len, default="")
    close = difflib.get_close_matches(first[:400], [line.strip()[:400] for line in lines], 1, 0.5)
    return close[0] if close else ""


def swap_blocks(code: str, reply: str) -> tuple[str, list[str]]:
    """Every SEARCH/REPLACE block in a reply that fits, and what's wrong with those that don't."""
    wrong: list[str] = []
    for find, put in _BLOCK.findall(reply):
        try:
            code = swap(code, find, put)
        except NotFound as exc:
            wrong.append(str(exc))
    return code, wrong


def has_blocks(reply: str) -> bool:
    return bool(_BLOCK.search(reply))
