# Changelog

## 1.0.0

OpenStitch is now a design agent. You say what an app should do, and you get something you can use: screens that lead to each other, buttons that do something, and one HTML file to keep or send.

### New

- **An agent that does the whole job.** It shows three directions, sets up a design system, draws the screens side by side, stitches them together, tries every button in a real browser and repairs what it finds. It says what it guessed and what still doesn't work
- **You stay in charge.** Say something while it works, stop it, or change anything by hand: point at an element, drag screens, sketch, edit the code, change colours and fonts without a model. Every change is signed and can be undone
- **Use it, then export it.** Play the screens as one app, then take it with you as a single HTML file that works offline, or as separate files
- **A library that helps small models.** 86 blocks, 36 looks, 35 recipes, about 700 photos, drawings, patterns, charts and maps, all in `assets/kit`. A 4B model on a laptop can make a working shop
- **A new interface**, for large and small windows, with sixteen themes to choose from
- **Finished projects to start from.** A cloth shop, a kayak guide, a library, a guest house, a pottery, a savings group, a repair café and a bakery open as your own copy, without a model
- **Your own model servers.** Ollama on any computer, llama.cpp, LM Studio, vLLM, or anything that speaks like OpenAI, added by address in Settings. No key needed unless the server asks for one
- **A spending limit.** The agent asks before going over it
- **Your rules and guides**, which it keeps to in every project

### Safer

- Every change is checked for known vulnerabilities and malware, and so is everything we install, every day, Docker images included
- Pillow, starlette, anyio, certifi and idna are on versions without known critical or high vulnerabilities
- Pictures are only opened when they are PNG, JPEG, WebP or GIF

### Changed

- Projects from 0.0.1 open and keep their look. Their screens can be used, exported and redrawn. Links between screens that were drawn by hand on the old canvas aren't carried over
- The backend now needs Chromium through Playwright, so its Docker image is about 2 GB
- `OLLAMA_DEFAULT_MODEL` is gone. Choose the model in the app
- Vite, Vitest and ESLint are on versions without known vulnerabilities. Tailwind, PostCSS and html2canvas are no longer dependencies of the interface

### Before you update

Copy the `data` folder (`backend/data` if you run it without Docker) somewhere safe. The database is brought up to date when the app starts.

### Not tried yet

Direct keys for OpenAI, Anthropic and Gemini. OpenRouter, Ollama and llama.cpp were used for testing. LM Studio and vLLM are supported from their documentation.
