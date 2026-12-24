<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./media/logo-dark.png">
    <img src="./media/logo.png" alt="OpenStitch" width="440">
  </picture>
</p>

<p align="center"><b>Say what an app should do. Get one you can use.</b></p>

<p align="center">
  <a href="https://github.com/heldernoid/openstitch/releases"><img src="https://img.shields.io/github/v/release/heldernoid/openstitch?label=release&color=c8322f" alt="Latest release"></a>
  <a href="https://github.com/heldernoid/openstitch/actions/workflows/check.yml"><img src="https://github.com/heldernoid/openstitch/actions/workflows/check.yml/badge.svg?branch=main" alt="Checks"></a>
  <a href="https://github.com/heldernoid/openstitch/actions/workflows/scan.yml"><img src="https://github.com/heldernoid/openstitch/actions/workflows/scan.yml/badge.svg?branch=main" alt="Daily scan for vulnerabilities"></a>
  <a href="./LICENSE"><img src="https://img.shields.io/github/license/heldernoid/openstitch?color=2f6f5e" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.11+-3776ab?logo=python&logoColor=white" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/react-19-149eca?logo=react&logoColor=white" alt="React 19">
  <a href="#models"><img src="https://img.shields.io/badge/runs_with-Ollama_%7C_llama.cpp_%7C_OpenAI_compatible-1b1613" alt="Runs with Ollama, llama.cpp and OpenAI compatible servers"></a>
</p>

OpenStitch is an open-source design agent that runs on your computer. You describe an app or a site. The agent chooses a direction with you, draws the screens, stitches them together, presses every button, and fixes what doesn't work. What you export is one HTML file that opens anywhere: pages change, lists filter, bags add up, forms answer.

It works with strong cloud models, and with small ones on your own computer: Ollama, llama.cpp, or any server that speaks like OpenAI.

<p align="center">
  <a href="./media/tour.mp4"><img src="./media/tour.webp" alt="A tour of OpenStitch: themes, a finished project, one colour changed on every screen, and two apps in use" width="900"></a>
  <br><sub>Forty seconds of it. <a href="./media/tour.mp4">Watch it sharper</a></sub>
</p>

---

## What it does

![A shop for printed cloth, drawn by OpenStitch](./media/workspace.jpg)

- **Asks which way to go.** Three real directions, each with its own idea, colours, type and opening, before anything else is drawn
- **Draws while you watch.** Up to six screens side by side. Say something halfway and it listens
- **Looks at its own work.** It opens each screen in a real browser, measures contrast, overlaps, cut-off words and button sizes, and repairs them. You see before and after
- **Makes it work.** Every control gets something to do. Then it uses the app like a person would and tells you what it tried
- **Says what it guessed**, with other choices one click away
- **Lets you do anything by hand.** Point at a part and change its words, size, colour, photo or where it leads. Change a colour or a font and every screen follows, without a model
- **Undoes everything**, yours and the agent's, step by step
- **Starts from words, a picture, a sketch, or something finished.** Eight working projects open as your own copy, without a model
- **Looks the way you like.** Sixteen themes for the app itself, eight light and eight dark
- **Uses the model you have.** On your computer, on another one in the house, or in the cloud
- **Stops at your limit.** It asks before spending more than you allow

![Eight finished projects to start from](./media/finished.jpg)

| | |
|---|---|
| ![Three directions to choose from](./media/directions.jpg) | ![Using the finished app](./media/play.jpg) |
| Three directions to choose from | The finished app, in use |
| ![Pointing at a button to change it](./media/point.jpg) | ![The library](./media/library.jpg) |
| Point at a part to change it, or to ask about it | The library the agent builds with |

## Export

**One file that works** has all screens, fonts, icons and photos inside. Send it to somebody, open it offline, put it on any web server. **Separate files** gives you a page for each screen, the design as CSS variables and JSON, a `DESIGN.md` and photo credits.

---

## Quick start

You need [Docker](https://docs.docker.com/get-docker/), and a model: [Ollama](https://ollama.com), another server of your own, or a key for a cloud model.

```bash
git clone https://github.com/heldernoid/openstitch
cd openstitch
cp .env.example .env     # keys are optional, you can add them in Settings
make up
```

Open <http://localhost:3000> and say what you want to make. No model yet? Open one of the finished projects there and try it.

> **Keep it private.** OpenStitch has no sign-in. Use it on your own computer or network, and don't put ports 3000 or 7001 on the internet.

## Models

Choose the model under the prompt. The agent works in one of two ways, depending on the model:

- **Strong models draw freely.** They plan, draw and check with their own judgment
- **Small models are led.** The code plans, from recipes and looks made beforehand, and the model chooses and writes the words. That is how a 4B model on a laptop makes a shop where everything works

What we saw while building this, for one app of three to five screens:

| Model | Where | Time | Cost |
|---|---|---|---|
| Claude Sonnet 5.6 | OpenRouter | 2 to 4 minutes | $0.40 to $1.00 |
| gpt-6-luna | OpenRouter | 1½ minutes | about $0.01 |
| qwen3.5:4b | Ollama, small laptop GPU | 2 to 6 minutes | nothing |
| qwen3.5-4b | llama.cpp, no GPU, 12 threads | about 4 minutes | nothing |

OpenRouter, Ollama and llama.cpp are the ones we test with. Direct keys for OpenAI, Anthropic and Gemini are supported too, but this version hasn't been tried with them yet: tell us if something is off. To start from a picture or a sketch, choose a model that can see.

### A server of your own

Ollama on this computer is found by itself. For anything else, go to **Settings, Models**:

- **Ollama on another computer**: press Change beside Ollama and write its address
- **llama.cpp, LM Studio, vLLM, or another server that speaks like OpenAI**: write its address under "Add another server", such as `http://192.168.1.20:8080`. It needs a key only if the server asks for one. OpenStitch works out what it is, which models it has, and whether they can see

With llama.cpp:

```bash
llama-server -m model.gguf --mmproj mmproj.gguf --host 0.0.0.0 -c 32768 --jinja
```

- `--host 0.0.0.0` lets OpenStitch reach it from Docker or another computer. It also opens it to your network, so do this only on one you trust
- `-c 32768` gives it room for a whole screen. Less than 16,000 is too little for most work
- `--mmproj` is for models that can see

If your own server is off, OpenStitch says so. It never goes over to a model that costs money by itself.

---

## The library

Everything the agent builds with is in [`assets/kit`](./assets/kit), as plain files you can read, change and add to:

- **86 blocks**: openings, shops, bookings, tables, boards, chats, phone screens and more, all working
- **36 looks**: colours, type and shape that belong together
- **35 recipes**: which screens a kind of product needs
- **Drawings, patterns, charts and maps** in the design's own colours
- **Hundreds of photos**, chosen by eye, all CC0 or public domain
- **`alive.js`**: the small script that makes screens work, from plain `data-` attributes

There are also 50+ brand references from [awesome-design-md](https://github.com/VoltAgent/awesome-design-md). Put your own in `design-systems/user/<name>/DESIGN.md` and it shows up in the look picker.

[CONTRIBUTING.md](./CONTRIBUTING.md) shows how to add a block, a look, a recipe, a photo or a guide. Most of these need no code.

---

## Keys

| | |
|---|---|
| `G` | Go to the prompt |
| `V` | Point at something |
| `P` | Use the app |
| `Ctrl/⌘ Z`, `Ctrl/⌘ Shift Z` | Undo, do again |
| `Esc` | Back out |

## Development

```bash
cd backend && uv sync --all-extras && uv run playwright install chromium
make dev-backend      # port 7001
make dev-frontend     # port 3000
make check            # types, lint and tests of both
make scan             # known vulnerabilities in what is installed
```

```
Frontend:  React, TypeScript, Vite, Zustand, React Flow, CodeMirror
Backend:   FastAPI, SQLite, Playwright (the agent's eyes)
```

How it all fits together is in [`.claude/CLAUDE.md`](./.claude/CLAUDE.md), for people and AI tools alike.

## Limits

- It designs working prototypes, not production apps. What people enter stays on the page and is gone when it's reloaded
- No accounts and no working together. It's for one person on their own computer
- Photos and fonts come from the internet while you design. The exported file doesn't need it

## Thanks

[Google Stitch](https://stitch.withgoogle.com), [screenshot-to-code](https://github.com/abi/screenshot-to-code) and [draw-a-ui](https://github.com/sawyerhood/draw-a-ui) for the idea. [awesome-design-md](https://github.com/VoltAgent/awesome-design-md) for the brand references. [Material Symbols](https://fonts.google.com/icons) (Apache 2.0), [IBM Plex](https://www.ibm.com/plex/) (OFL), [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) (OFL) and the photographers on [Wikimedia Commons](https://commons.wikimedia.org), named in [`photos.yaml`](./assets/kit/photos.yaml).

## License

MIT. See `LICENSE`.
