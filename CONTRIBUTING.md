# Contributing to OpenStitch

Thank you for helping. The most useful things to add are often not code: a block, a look, a recipe or a guide makes every model draw better, small ones most of all.

## Set up

```bash
git clone https://github.com/heldernoid/openstitch
cd openstitch
cd backend && uv sync --all-extras && uv run playwright install chromium && cd ..
cd frontend && pnpm install && cd ..
make dev-backend     # one terminal
make dev-frontend    # another, then open http://localhost:3000
```

## Add to the library

Everything is in [`assets/kit`](./assets/kit). Restart the backend to see a change, and open **Library** in the app to look at it in every look. `cd backend && uv run pytest tests/test_kit.py` tells you what's wrong.

### A block

In one of the files in `blocks/`. It's HTML with holes, and a sample that shows what goes into them:

```html
<!--block closing-band
use: The last ask on a page. One line, one button, full colour.
sample: {tone: brand, title: The wind drops at ten, button: {label: Plan tomorrow, goto: Plan}}
-->
<section class="tone-{{tone}}">… {{title}} … <a href="#" data-goto="{{button.goto}}" class="btn">{{button.label}}</a> …</section>
<!--/block-->
```

- `use` is what the agent chooses by. Say what it's for, not how it looks
- Colours only by role: `bg-surface`, `text-muted`, `tone-brand`. Never a hex value
- The sample is about something real and particular. No lorem ipsum, no "Your title here"
- Everything that looks pressable does something. The `data-` attributes are explained under "It has to work" in [`prompts.py`](./backend/src/agent/prompts.py)
- It works at 390 px and at 1280 px

### A look

In `looks.yaml`. It needs an idea in one sentence ("A harbour notice board: cold white, deep water, one buoy-orange mark"), and colours that can be read. The tests measure contrast.

### A recipe

In `recipes.yaml`: which screens a kind of product needs, and which blocks go on them. Small models build from these.

### A photo

In `photos.yaml`. Only CC0 or public domain, with its author, licence and page. The first words say what it's a photo of. No photos where a person could mind being in an advert.

### A theme for the app

One line in `frontend/src/theme/themes.ts`: a tint, a colour for the main buttons and four colours of silk. Everything else is worked out. Buttons are never red or blue, because red is the person and blue is the agent. The tests measure contrast.

### A finished project to start from

Make it in the app until nothing on it is dead, then keep it:

```bash
cd backend && uv run python -m src.agent.starters <project id> <folder-name> "What it is, in one line" <place in the row>
```

It goes to `assets/kit/starters`. The tests open it and press everything. Only photos anyone may use, and no real people or businesses.

### A guide

A YAML file in [`backend/src/skills`](./backend/src/skills). `description` says when the agent should read it, `instructions` what it should know. Write about judgement ("People scan down one column and then across one row. Help both"), not about HTML.

### A brand reference

`design-systems/user/<name>/DESIGN.md` for yourself. For everybody, contribute to [awesome-design-md](https://github.com/VoltAgent/awesome-design-md).

## Change the code

Read [`.claude/CLAUDE.md`](./.claude/CLAUDE.md) first. It's written for AI tools and for people.

1. One scope per pull request
2. `make check` passes: types, lint and tests on both sides. If you changed a dependency, `make scan` too
3. New behaviour has a test
4. Colours in the app come from CSS variables
5. No generated noise: comments that repeat the code, empty docstrings, unused options
6. You looked at it in the browser, in light and dark. Add a picture to the pull request when something looks different
7. Fill in the AI disclosure in the pull request, also when you used none

## Report a problem

Open an issue with what you did, what happened and what you expected, and say which model you used. A screenshot of the canvas helps a lot. Don't paste your keys.
