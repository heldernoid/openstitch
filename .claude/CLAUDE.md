# OpenStitch, for people and AI tools who change it

The primary reference for working on this code. `AGENTS.md`, `.cursor/rules`, `.github/copilot-instructions.md` and the others point here.

## What it is

A design agent that runs on somebody's own computer. They say what an app should do. The agent chooses a direction with them, draws the screens as HTML, stitches them together, tries them out and repairs them. The result is a prototype that works, exported as one HTML file. It isn't a code generator for production apps.

| Part | With |
|---|---|
| Frontend | React 19, TypeScript, Vite, Zustand, @xyflow/react, CodeMirror 6, plain CSS |
| Backend | FastAPI, Python 3.11+, SQLite (aiosqlite), Playwright |
| Models | Ollama, llama.cpp and OpenRouter (tested), other servers that speak like OpenAI, OpenAI, Anthropic, Gemini |

## Ideas that hold it together

Keep these when you change something.

1. **The agent and the person use the same operations.** Everything goes through the desk (`agent/desk.py`), is signed `agent` or `you`, and can be undone.
2. **It looks at its own work.** Nothing counts as done until a real browser has opened it, measured it and pressed its buttons.
3. **It's honest.** It says what it guessed, what wasn't drawn and what still doesn't work.
4. **The design is data.** Colours, type and shape live in one place and reach the screens as CSS variables, so changing them needs no model.
5. **Small models are led, strong ones are free.** What a small model can't do (plan, draw, judge pictures), code and the kit do for it.
6. **Plain words** in the interface and in what the agent says. No jargon, no praise, no exclamation marks.

## How a request runs

```
Composer → POST /api/projects/{id}/runs → Studio picks the model and the way of working
   strong model → Director (director.py): a tool loop. Sets a design, sends painters, looks, edits, stitches, tries
   small model  → Guided (guided.py): code plans from recipes and looks, the model picks and writes the words
Painters (paint.py) draw screens side by side. Each is measured (eyes.py) and repaired
Desk stores the result. Runs (runs.py) writes every event down and sends it over /ws/runs/{id}
```

A run goes on when nobody is watching. A page that connects again gets everything after `?after=<seq>`. The person can say something, answer a question or stop at any time.

## Where things are

```
backend/src/agent/
  studio      starts runs: the model, the guides and rules it should know, who does the work
  director    the tool loop for strong models. guided: the way for small ones
  directions  three ways to go, shown before drawing
  paint       draws one screen, streams it, repairs it
  prompts     what the agent knows about its job, in words
  desk        one project: design, shared parts, screens, history, undo
  runs        events, questions, steering, the spending limit
  page        puts a stored screen together: head, shared parts, body
  design      the design system as data. DESIGN.md is written from it
  kit, template, drawn     blocks by name, their small template language, and charts, maps and patterns drawn by code
  eyes, look.js            opens screens in Chromium, takes pictures, measures
  stitch, press.js, use.js says what a control does, finds dead ones, uses the app like a person
  app         all screens as one app, and the export
  web         the only way out to Tailwind, fonts, icons and photos. An allow-list, with a cache
  starters    finished projects that open as your own copy, from assets/kit/starters
  photos      finds a photo: our shelf first, then Wikimedia Commons
  llm, catalogue           one way to talk to every provider, and what each model can do
  servers                  people's own model servers: found by address, kept in the settings
backend/src/routers/       thin: they read a request and call the agent package
backend/src/skills/        guides the agent reads when the work calls for them
assets/kit/                blocks, looks, recipes, starters, photos, drawings, alive.js. See CONTRIBUTING.md

frontend/src/
  home/ agent/ canvas/ drawer/ play/ settings/ library/     one folder per place in the app
  theme/           the app's themes, and the silk on the front page (a shader)
  lib/api.ts       every request and every run event, typed
  lib/bridge.ts    the script inside a drawn screen, for pointing and measuring
  lib/edit.ts      changes by hand, on the stored HTML
  store/           project (what's on the desk), run (what's happening), ui (what's open), library
  index.css        all styles. The colours in them come from theme/themes.ts
```

## Things you'd trip over

**Screens**
- A stored screen is a complete HTML file, but its `<head>` is ours and is written again from the design whenever it's saved. Never edit the head of a stored screen.
- Shared parts (nav, footer) sit between `<!--part:nav-->` and `<!--/part:nav-->`. Changing one in any screen changes it in all of them.
- Kit pieces are stored expanded, and shown to models and in the code tab in their short form (`kit.collapse`).
- A screen from before the agent has another `framework` than `html_tailwind`. `lib/legacy.ts` renders it. It can be redrawn, not edited by hand.

**What a control does** is written on it: `data-goto="Bag"`, `data-add`, `data-open`, `data-tabs`, `data-sum` and so on. `assets/kit/alive.js` makes them work, and `prompts.PAPER` teaches them. When you add one, change both, and `press.js` if it needs to know that the control isn't dead.

**Running model output**
- It runs, so it never runs as us: only in frames with `sandbox="allow-scripts"` and no `allow-same-origin`, and `/app` is sent with a CSP sandbox. Don't loosen this.
- The agent's browser only reaches what `web.py` allows.
- A drawn script can loop for good. Everything `eyes.py` asks of a page has a time limit, so give one to anything you add.

**Runs**
- An event has a `type` and a flat shape. Adding or changing one means `runs.py` or whoever tells it, `lib/api.ts`, and `agent/Thread.tsx`, in the same change.
- `doing` and `ink` are only live. Everything else is stored and shown again after a reload.
- When the limit is reached, the run asks. It doesn't stop by itself.

**Models**
- Prices, sight and tool support come from the provider's own list where there is one (`catalogue.py`). Never assume tools or pictures.
- A server of somebody's own has the id `server-…`, and its models `server-…/name`. Ollama is always `ollama`, wherever it is. No key is needed for these, and their keys are never sent to the page.
- When someone chose a model of their own and it's away, say so. Never go over to one that costs money.
- Keys set in Settings win over `.env`, which only fills empty ones at startup.
- The API masks keys. They are stored as they are, so the database file is private.

**Skills (guides)**: seeding at startup updates the text of ours, never whether they're on. People's own guides are left alone.

## Rules for code

- **Colours come from CSS variables**, which `theme/themes.ts` works out for every theme, and styles live in `index.css` as classes. Inline styles are only for values that come from data. Red thread (`--you`) is the person, blue thread (`--agent`) is the agent, everywhere.
- **No `any`**, no `as any`. `mypy --strict`.
- **Zustand with selectors**: `useProject((s) => s.project)`. No state passed down through many levels. A selector never makes a new list or object (`?? []`), or the page renders without end.
- **No `useEffect` where an event handler or a derived value does.**
- **Comments say why**, or what isn't obvious. No banners, no docstrings that repeat the name, no `console.log`.
- **Every control has a name** a screen reader can say, works with the keyboard, and is at least 28 px on desktop.
- **Every new dependency needs a reason** in the pull request, is at least a week old and pinned to an exact version. Both package managers enforce the week.
- Text for people: short sentences, sentence case, say what happens.

## Checks

```bash
make check       # types, lint, tests, for both sides
make scan        # known vulnerabilities and malware in both lockfiles, with OSV-Scanner
make up          # the real thing, in Docker. The frontend has no hot reload there
```

Tests that talk to a model use fakes (`backend/tests/conftest.py`). `tests/test_app.py` uses a real browser and needs `uv run playwright install chromium` once. `tests/test_kit.py` checks every block in every look, and the contrast of every look, so run it after touching `assets/kit`.

CI (`.github/workflows`) runs both on every push and pull request, and scans the lockfiles and Docker images every day. Malware and anything critical or high fails, in an image only when it has a fix. If there's no way around one, it goes in `osv-scanner.toml` with a reason, who approved it and an end date. Never lower a limit to get a build through.

Pictures from outside are opened with `agent/pictures.py`, which knows four formats. Never `Image.open` on them directly.

Then look at it: open the app, in a light and a dark theme, and use what you changed.

## Commits and pull requests

- `feat: …`, `fix: …`, `docs: …`, `build: …`, in plain words. One scope each
- Frontend and backend sides of one change go together
- Update this file, the README or CONTRIBUTING when what they say is no longer true
