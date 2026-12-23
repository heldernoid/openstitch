# OpenStitch, for AI tools

Read [`.claude/CLAUDE.md`](../.claude/CLAUDE.md) before changing anything. It has the architecture, the rules and the checks. In short:

1. **Colours in the app come from CSS variables** (`var(--bg-surface)`, `var(--text)`), and styles live in `frontend/src/index.css`.
2. **No `any`** in TypeScript. `mypy --strict` in Python.
3. **Frontend and backend change together** when a run event or an API shape changes (`frontend/src/lib/api.ts`, `backend/src/agent/runs.py`).
4. **Never render model output outside a sandboxed frame.**
5. **No noise**: comments say why, not what. One scope per pull request.
6. **`make check` passes** before you commit.
