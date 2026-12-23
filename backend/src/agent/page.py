"""Puts a screen together: one shared head, shared parts, and the body that was drawn.

A stored screen is always a complete HTML file. Its head is ours and is rebuilt from the
project's design, so changing a colour changes every screen without drawing any of them.
"""

from __future__ import annotations

import html as htmllib
import json
import re

from .design import Design, contrast, derived, rgb

_FENCE_OPEN = re.compile(r"^\s*```[a-zA-Z]*\s*\n")
_FENCE_CLOSE = re.compile(r"\n\s*```\s*$")
_THINK = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.DOTALL | re.IGNORECASE)
_BODY = re.compile(r"<body\b([^>]*)>(.*?)(?:</body\s*>|\Z)", re.DOTALL | re.IGNORECASE)
_HEAD = re.compile(r"<head\b[^>]*>(.*?)</head\s*>", re.DOTALL | re.IGNORECASE)
_STYLE = re.compile(r"<style\b([^>]*)>.*?</style\s*>", re.DOTALL | re.IGNORECASE)
_CDN = re.compile(
    r"<script\b[^>]*(?:cdn\.tailwindcss\.com|tailwind\.min\.js)[^>]*>\s*</script\s*>",
    re.IGNORECASE,
)
_CONFIG = re.compile(r"<script\b[^>]*>\s*tailwind\.config\s*=.*?</script\s*>", re.DOTALL | re.IGNORECASE)
_PART = re.compile(
    r"<!--\s*part:([a-z][a-z0-9-]*)\s*-->(?:(?:(?!<!--\s*part:).)*?<!--\s*/part:\1\s*-->)?",
    re.DOTALL,
)
_GOTO_TAG = re.compile(r"<[a-zA-Z][^<>]*\bdata-goto=(\"[^\"]*\"|'[^']*')[^<>]*>")
_CURRENT = re.compile(r"\saria-current=(\"[^\"]*\"|'[^']*')")

DEVICES: dict[str, tuple[int, int]] = {
    "desktop": (1280, 800),
    "tablet": (820, 1180),
    "phone": (390, 844),
}


def body_of(raw: str) -> str:
    """What the model drew, whatever wrapping it came in: `<body ...>...</body>`."""
    text = _THINK.sub("", raw).strip()
    start = re.search(r"<!doctype|<html\b|<body\b", text, re.IGNORECASE)
    if start:
        text = text[start.start() :]
    text = _FENCE_CLOSE.sub("", _FENCE_OPEN.sub("", text)).strip()

    own_styles = ""
    head = _HEAD.search(text)
    if head:
        kept = [m.group(0) for m in _STYLE.finditer(head.group(1)) if "openstitch" not in m.group(1)]
        own_styles = "\n".join(kept)

    body = _BODY.search(text)
    if body:
        attrs, inner = body.group(1).rstrip(), body.group(2).strip()
    else:
        attrs = ""
        inner = _HEAD.sub("", text)
        inner = re.sub(r"<!doctype[^>]*>|</?html\b[^>]*>|</body\s*>", "", inner, flags=re.IGNORECASE).strip()
    inner = _CONFIG.sub("", _CDN.sub("", inner))
    # A screen's own script runs in the app, which hands it the screen. A still picture doesn't need it.
    inner = re.sub(r"<script\b(?![^>]*\btype=)([^>]*)>", r'<script type="screen"\1>', inner)
    if own_styles:
        inner = f"{own_styles}\n{inner}"
    return f"<body{attrs}>\n{inner.strip()}\n</body>"


def looks_finished(raw: str) -> bool:
    return bool(re.search(r"</body\s*>|</html\s*>", raw, re.IGNORECASE))


def _font_links(design: Design) -> str:
    links = []
    for family in dict.fromkeys([design.fonts.headline, design.fonts.body]):
        slug = family.replace(" ", "+")
        links.append(
            f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
            f'family={slug}:wght@400;500;600;700;800&display=swap">'
        )
    links.append(
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
        'family=Material+Symbols+Rounded:FILL@0..1&display=block">'
    )
    return "\n".join(links)


def _triple(hex_value: str) -> str:
    return " ".join(map(str, rgb(hex_value)))


def design_vars(design: Design) -> dict[str, str]:
    """Every choice in the design as a CSS variable. Changing these restyles a page live."""
    out = {f"--c-{k}": _triple(v) for k, v in design.colors.items()}
    out |= {f"--k-{k}": _triple(v) for k, v in design.colors.items()}
    out |= {f"--k-{k}": _triple(v) for k, v in derived(design).items()}
    out["--c-water"] = _triple(derived(design)["water"])
    on_ink = "#000000" if contrast(derived(design)["ink-primary"], "#000000") > 7 else "#ffffff"
    out |= {
        "--k-on-ink-primary": _triple(on_ink),
        "--f-headline": f"'{design.fonts.headline}'",
        "--f-body": f"'{design.fonts.body}'",
        "--r": design.radius,
        "--r-btn": {"soft": "var(--r)", "pill": "999px", "square": "0px"}[design.buttons],
        "--w-headline": str(design.weight),
        "--track": {"tight": "-0.025em", "normal": "0em", "wide": "0.03em"}[design.tracking],
        "--case": design.case,
        "--line": {"none": "0px", "thin": "1px", "thick": "2px"}[design.line],
        "--space": {
            "tight": "clamp(2rem, 4vw, 3.5rem)",
            "normal": "clamp(3rem, 6vw, 5.5rem)",
            "airy": "clamp(4rem, 9vw, 8.5rem)",
        }[design.space],
        "--sh": {
            "none": "none",
            "soft": "0 1px 2px rgb(0 0 0 / .05), 0 4px 14px rgb(0 0 0 / .05)",
            "lifted": "0 2px 4px rgb(0 0 0 / .06), 0 18px 40px -12px rgb(0 0 0 / .18)",
            "hard": "4px 4px 0 rgb(var(--k-on-background))",
        }[design.shadow],
    }
    return out


def _tone(name: str, **colors: str) -> str:
    inner = " ".join(f"--c-{k.replace('_', '-')}: var(--k-{v});" for k, v in colors.items())
    return f".tone-{name} {{ {inner} color: rgb(var(--c-on-background)); background-color: rgb(var(--c-background)); }}"


# A band can change tone. Everything inside follows, because it all reads the same names.
_TONES = "\n".join(
    [
        # Plain puts everything back, for a plain card inside a coloured band.
        _tone(
            "plain",
            background="background",
            on_background="on-background",
            surface="surface",
            surface_alt="surface-alt",
            on_surface="on-surface",
            muted="muted",
            border="border",
            primary="primary",
            primary_hover="primary-hover",
            on_primary="on-primary",
        ),
        _tone(
            "tint",
            background="surface",
            on_background="on-surface",
            surface="background",
            surface_alt="surface-alt",
            on_surface="on-background",
            muted="muted",
            border="border",
            primary="primary",
            primary_hover="primary-hover",
            on_primary="on-primary",
        ),
        _tone(
            "brand",
            background="primary",
            on_background="on-primary",
            surface="brand-soft",
            surface_alt="brand-line",
            on_surface="on-primary",
            muted="brand-muted",
            border="brand-line",
            primary="on-primary",
            primary_hover="brand-muted",
            on_primary="primary",
        ),
        _tone(
            "dark",
            background="on-background",
            on_background="background",
            surface="ink-soft",
            surface_alt="ink-line",
            on_surface="background",
            muted="ink-muted",
            border="ink-line",
            primary="ink-primary",
            primary_hover="ink-muted",
            on_primary="on-ink-primary",
        ),
    ]
)

_PIECES = """
*, ::before, ::after { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; scroll-behavior: smooth; }
body { margin: 0; font-family: var(--f-body), ui-sans-serif, system-ui, sans-serif;
  color: rgb(var(--c-on-background)); background-color: rgb(var(--c-background)); -webkit-font-smoothing: antialiased; }
h1, h2, h3, .display, .title, .heading { font-family: var(--f-headline), ui-sans-serif, system-ui, sans-serif;
  font-weight: var(--w-headline); text-wrap: balance; }
.display { font-size: clamp(2.5rem, 6.2vw, 5rem); line-height: 1.02; letter-spacing: var(--track); text-transform: var(--case); }
.half { container-type: inline-size; }
.half .display { font-size: clamp(2.25rem, 11.5cqi, 5rem); }
.title { font-size: clamp(1.75rem, 3.6vw, 2.9rem); line-height: 1.1; letter-spacing: var(--track); text-transform: var(--case); }
.heading { font-size: 1.1875rem; line-height: 1.3; }
.lead { font-size: clamp(1.0625rem, 1.5vw, 1.25rem); line-height: 1.6; color: rgb(var(--c-muted)); text-wrap: pretty; }
.wrap { width: 100%; max-width: 1200px; margin-inline: auto; padding-inline: clamp(1.25rem, 4vw, 3rem); }
.band { padding-block: var(--space); }
.card { background-color: rgb(var(--c-surface)); color: rgb(var(--c-on-surface)); border: var(--line) solid rgb(var(--c-border));
  border-radius: calc(var(--r) * 1.5); box-shadow: var(--sh); }
.btn { display: inline-flex; align-items: center; justify-content: center; gap: .5rem; min-height: 2.75rem; padding: .625rem 1.25rem;
  border-radius: var(--r-btn); border: max(var(--line), 1px) solid rgb(var(--c-primary)); background-color: rgb(var(--c-primary)); color: rgb(var(--c-on-primary));
  font-weight: 600; font-size: .9375rem; line-height: 1.2; text-decoration: none; cursor: pointer; white-space: nowrap;
  transition: background-color .15s, border-color .15s, transform .15s; }
.btn:hover { background-color: rgb(var(--c-primary-hover)); border-color: rgb(var(--c-primary-hover)); }
.btn:active { transform: translateY(1px); }
.btn-line { background-color: transparent; color: rgb(var(--c-on-background)); border-color: rgb(var(--c-on-background) / .35); }
.btn-line:hover { background-color: rgb(var(--c-on-background) / .07); border-color: rgb(var(--c-on-background) / .6); }
.btn-quiet { background-color: transparent; border-color: transparent; color: rgb(var(--c-on-background)); }
.btn-quiet:hover { background-color: rgb(var(--c-on-background) / .07); border-color: transparent; }
.btn-small { min-height: 2.5rem; padding: .375rem .875rem; font-size: .875rem; }
.chip { display: inline-flex; align-items: center; gap: .375rem; min-height: 1.75rem; padding: .125rem .75rem; border-radius: 999px;
  font-size: .8125rem; font-weight: 600; background-color: rgb(var(--c-primary) / .12); color: rgb(var(--c-on-background)); white-space: nowrap; }
.field { width: 100%; min-height: 2.75rem; padding: .625rem .875rem; border-radius: var(--r); border: max(var(--line), 1px) solid rgb(var(--c-border));
  background-color: rgb(var(--c-background)); color: rgb(var(--c-on-background)); font: inherit; font-size: 1rem; }
.field::placeholder { color: rgb(var(--c-muted)); }
:focus-visible { outline: 3px solid rgb(var(--c-primary) / .5); outline-offset: 2px; }
.icon { font-family: 'Material Symbols Rounded'; font-weight: 400; font-style: normal; font-size: 1.35em; line-height: 1; letter-spacing: normal;
  text-transform: none; display: inline-block; white-space: nowrap; direction: ltr; font-feature-settings: 'liga'; user-select: none; flex-shrink: 0; }
.icon.fill, [aria-current=page] .icon { font-variation-settings: 'FILL' 1; }
img[data-photo] { background: rgb(var(--c-surface-alt)); object-fit: cover; }
img[data-photo]:not([src]) { content: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='4' height='3'/%3E"); background: linear-gradient(155deg, rgb(var(--c-surface-alt)) 55%, rgb(var(--c-primary) / 0.22) 55.2%); }
.no-bar { scrollbar-width: none; }
[hidden] { display: none !important; }
[class*=state-] { background-color: rgb(var(--c-muted)); }
.state-good { background-color: rgb(var(--c-success)); }
.state-wait { background-color: rgb(var(--c-warning)); }
.state-bad { background-color: rgb(var(--c-error)); }
@media (prefers-reduced-motion: reduce) { *, ::before, ::after { animation: none !important; transition: none !important; } }
"""


def head_of(design: Design, title: str) -> str:
    config = {
        "theme": {
            "extend": {
                "colors": {n: f"rgb(var(--c-{n}) / <alpha-value>)" for n in design.colors},
                "fontFamily": {
                    "headline": ["var(--f-headline)", "ui-sans-serif", "sans-serif"],
                    "body": ["var(--f-body)", "ui-sans-serif", "sans-serif"],
                },
                "borderRadius": {
                    "DEFAULT": "var(--r)",
                    "sm": "calc(var(--r) * 0.5)",
                    "md": "calc(var(--r) * 0.75)",
                    "lg": "var(--r)",
                    "xl": "calc(var(--r) * 1.5)",
                    "2xl": "calc(var(--r) * 2)",
                },
                "boxShadow": {"look": "var(--sh)"},
                # A screen is shown whole on the canvas, where the window has no useful height.
                "height": {"screen": "var(--screen, 100vh)"},
                "minHeight": {"screen": "var(--screen, 100vh)"},
            }
        }
    }
    variables = " ".join(f"{k}: {v};" for k, v in design_vars(design).items())
    return f"""<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{htmllib.escape(title)}</title>
{_font_links(design)}
<style id="openstitch-design">:root {{ {variables} }}</style>
<style id="openstitch-pieces">{_PIECES}{_TONES}</style>
<script src="https://cdn.tailwindcss.com?plugins=forms,container-queries"></script>
<script>tailwind.config = {json.dumps(config)}</script>
</head>"""


def _mark_current(part: str, screen_name: str) -> str:
    """Marks the link to this screen as where you are. Only the first: people are in one place."""
    marked = False

    def mark(match: re.Match[str]) -> str:
        nonlocal marked
        tag = _CURRENT.sub("", match.group(0))
        target = htmllib.unescape(match.group(1)[1:-1]).strip().lower()
        if marked or target != screen_name.strip().lower():
            return tag
        marked = True
        close = "/>" if tag.endswith("/>") else ">"
        return f'{tag[: -len(close)]} aria-current="page"{close}'

    return _GOTO_TAG.sub(mark, part)


def fill_parts(body: str, parts: dict[str, str], screen_name: str) -> str:
    """Puts the shared header, footer and so on where the screen asks for them."""

    def fill(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in parts:
            return match.group(0)
        inside = _mark_current(parts[name].strip(), screen_name)
        return f"<!--part:{name}-->\n{inside}\n<!--/part:{name}-->"

    return _PART.sub(fill, body)


def unfill(code: str) -> str:
    """The shared parts as only their places again."""
    return _PART.sub(lambda m: f"<!--part:{m.group(1)}-->", code)


def parts_used(code: str) -> list[str]:
    return list(dict.fromkeys(m.group(1) for m in _PART.finditer(code)))


_SIDE = re.compile(
    r"(<body\b[^>]*>\s*(?:<style\b.*?</style>\s*)*)(<!--part:nav-->\s*(?:<!--kit:(?:(?!-->).)*-->)?\s*<aside\b.*?<!--/part:nav-->)(.*)(</body>)",
    re.DOTALL,
)


def beside(body: str) -> str:
    """Side navigation belongs next to the page. Painters forget to say so, so it's said here."""
    return _SIDE.sub(r'\1<div class="lg:flex">\n\2\n<div class="min-w-0 flex-1">\3</div>\n</div>\n\4', body)


_HEAD = re.compile(r"<head\b[^>]*>(.*?)</head>", re.DOTALL | re.IGNORECASE)
_OLD = '<meta name="openstitch" content="old">'


def old_head(code: str, design: Design) -> str:
    """The head of a screen from before there was a design. Its colours and fonts are only written there."""
    found = _HEAD.search(code)
    if not found or _OLD in found.group(1):
        return found.group(0) if found else ""
    if 'id="openstitch-design"' in found.group(1) or "tailwind" not in found.group(1):
        return ""
    variables = " ".join(f"{k}: {v};" for k, v in design_vars(design).items())
    return f"<head>\n{_OLD}\n<style>:root {{ {variables} }}</style>\n{found.group(1).strip()}\n</head>"


def assemble(raw: str, design: Design, parts: dict[str, str], name: str, head: str = "") -> str:
    body = beside(fill_parts(body_of(raw), parts, name))
    return f'<!DOCTYPE html>\n<html lang="en">\n{head or head_of(design, name)}\n{body}\n</html>\n'


def body_text(code: str) -> str:
    """The part of a stored screen the agent reads and edits. The head isn't its business."""
    return body_of(code)


def gotos(code: str) -> list[str]:
    """Names of the screens this one leads to. "start" and "back" are places too, but not screens."""
    names = (htmllib.unescape(m.group(1)[1:-1]).strip() for m in _GOTO_TAG.finditer(code))
    return list(dict.fromkeys(n for n in names if n and n.lower() not in ("start", "back")))


def rename_goto(code: str, old: str, new: str) -> str:
    def swap(match: re.Match[str]) -> str:
        value = match.group(1)
        if htmllib.unescape(value[1:-1]).strip().lower() != old.strip().lower():
            return match.group(0)
        return match.group(0).replace(value, f'"{htmllib.escape(new)}"', 1)

    return _GOTO_TAG.sub(swap, code)


def outline(code: str) -> str:
    """A screen in a few words: its headings and what can be pressed."""
    body = body_of(code)
    clean = re.sub(r"<(script|style|svg)\b.*?</\1\s*>", "", body, flags=re.DOTALL | re.I)

    def words(tags: str, most: int) -> list[str]:
        found = re.findall(rf"<({tags})\b[^>]*>(.*?)</\1\s*>", clean, re.DOTALL | re.I)
        texts = (" ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", t)).split())[:60] for _, t in found)
        return list(dict.fromkeys(t for t in texts if t))[:most]

    heads, presses = words("h1|h2|h3", 10), words("button", 8)
    out = "headings: " + "; ".join(heads) if heads else "no headings"
    if presses:
        out += " | buttons: " + "; ".join(presses)
    return out


def as_site(code: str, files: dict[str, str]) -> str:
    """A screen as a page of its own, where links lead to the other files."""

    def link(match: re.Match[str]) -> str:
        tag = match.group(0)
        target = files.get(htmllib.unescape(match.group(1)[1:-1]).strip().lower())
        if not target:
            return tag
        if tag[:2].lower() == "<a":
            plain = re.sub(r"\shref=(\"[^\"]*\"|'[^']*')", "", tag)
            return f'{plain[:2]} href="{target}"{plain[2:]}'
        return f"{tag[:-1]} onclick=\"location.href='{target}'\">"

    return re.sub(r"<!--/?kit\b.*?-->|<!--/kit-->", "", _GOTO_TAG.sub(link, code), flags=re.DOTALL)


def design_doc(design: Design, product: str) -> str:
    """The design in words, for people and for other tools."""
    colors = "\n".join(f"| {name} | `{value}` |" for name, value in design.colors.items())
    return f"""# {product}: {design.name}

{design.idea}

## Colours

| Name | Value |
|---|---|
{colors}

## Type

Headlines: {design.fonts.headline}, weight {design.weight}, {design.tracking} letter spacing{", uppercase" if design.case == "uppercase" else ""}.
Text: {design.fonts.body}.

## Shape

Corners {design.radius}. Buttons {design.buttons}. Shadows {design.shadow}. Lines {design.line}. Spacing {design.space}.
{chr(10) + design.notes + chr(10) if design.notes else ""}"""
