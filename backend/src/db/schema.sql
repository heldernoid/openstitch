-- OpenStitch - single-file schema (authoritative, run once on a fresh database)

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    canvas_snapshot_json TEXT,
    design_md TEXT,
    design_json TEXT,
    parts_json TEXT,
    device TEXT NOT NULL DEFAULT 'desktop',
    spent REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS screens (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    framework TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    thumbnail_data_url TEXT,
    device TEXT NOT NULL DEFAULT 'desktop',
    height INTEGER NOT NULL DEFAULT 0,
    shot TEXT NOT NULL DEFAULT '',
    problems_json TEXT NOT NULL DEFAULT '[]',
    x REAL,
    y REAL,
    take_of TEXT
);

CREATE TABLE IF NOT EXISTS screen_versions (
    id TEXT PRIMARY KEY,
    screen_id TEXT NOT NULL REFERENCES screens(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    prompt TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT 'agent'
);

-- One request to the agent, from the first word to the last picture.
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    prompt TEXT NOT NULL,
    asked_json TEXT NOT NULL DEFAULT '{}',
    state TEXT NOT NULL DEFAULT 'running',
    model TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    spent REAL NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    ended_at TEXT
);

-- Everything that happened in a run, in order, so it can be watched again.
CREATE TABLE IF NOT EXISTS run_events (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    event_json TEXT NOT NULL,
    PRIMARY KEY (run_id, seq)
);

-- What was before and after each change, whoever made it. This is what undo reads.
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    run_id TEXT,
    author TEXT NOT NULL,
    what TEXT NOT NULL,
    before_json TEXT NOT NULL,
    after_json TEXT NOT NULL,
    undone INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rules (
    id TEXT PRIMARY KEY,
    project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flow_edges (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    source_screen_id TEXT NOT NULL REFERENCES screens(id) ON DELETE CASCADE,
    target_screen_id TEXT NOT NULL REFERENCES screens(id) ON DELETE CASCADE,
    trigger_selector TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    transition TEXT NOT NULL DEFAULT 'slide'
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skills (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    body         TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    examples     TEXT NOT NULL DEFAULT '',
    parameters   TEXT NOT NULL DEFAULT '[]',
    param_values TEXT NOT NULL DEFAULT '{}',
    category     TEXT NOT NULL DEFAULT 'general',
    scope        TEXT NOT NULL DEFAULT 'global',
    project_id   TEXT REFERENCES projects(id) ON DELETE CASCADE,
    is_active    INTEGER NOT NULL DEFAULT 1,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

