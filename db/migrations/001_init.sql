CREATE TABLE projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
  requirement TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE tasks (
  id TEXT PRIMARY KEY, project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
  title TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'queued',
  route TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE steps (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL, agent TEXT NOT NULL, tool TEXT NOT NULL DEFAULT '',
  args TEXT NOT NULL DEFAULT '{}', deps TEXT NOT NULL DEFAULT '[]',
  state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
  exit_code INTEGER, output TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
  trust TEXT NOT NULL DEFAULT 'untrusted', started_at TEXT, finished_at TEXT
);
CREATE INDEX steps_task ON steps(task_id, seq);
CREATE INDEX steps_state ON steps(state);
CREATE TABLE artifacts (
  id TEXT PRIMARY KEY, step_id TEXT REFERENCES steps(id) ON DELETE SET NULL,
  task_id TEXT NOT NULL, sha256 TEXT NOT NULL, path TEXT NOT NULL,
  mime TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL DEFAULT 0,
  provenance TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE INDEX artifacts_sha ON artifacts(sha256);
CREATE TABLE findings (
  id TEXT PRIMARY KEY, task_id TEXT NOT NULL, step_id TEXT,
  severity TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
  confidence REAL NOT NULL DEFAULT 0.5, evidence TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL
);
CREATE INDEX findings_task ON findings(task_id);
CREATE TABLE knowledge (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
  body TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', approved INTEGER NOT NULL DEFAULT 0,
  embedding BLOB, created_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE knowledge_fts USING fts5(title, body, content='knowledge', content_rowid='rowid');
CREATE TRIGGER knowledge_ai AFTER INSERT ON knowledge BEGIN
  INSERT INTO knowledge_fts(rowid, title, body) VALUES (new.rowid, new.title, new.body);
END;
CREATE TRIGGER knowledge_ad AFTER DELETE ON knowledge BEGIN
  INSERT INTO knowledge_fts(knowledge_fts, rowid, title, body) VALUES('delete', old.rowid, old.title, old.body);
END;
CREATE TABLE edges (
  src TEXT NOT NULL, dst TEXT NOT NULL, rel TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY (src, dst, rel)
);
CREATE TABLE events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, topic TEXT NOT NULL,
  task_id TEXT, step_id TEXT, payload TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX events_ts ON events(ts);
CREATE TABLE approvals (
  id TEXT PRIMARY KEY, task_id TEXT, step_id TEXT, capability TEXT NOT NULL,
  target TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
  reason TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, decided_at TEXT
);
CREATE TABLE agents (
  name TEXT PRIMARY KEY, role TEXT NOT NULL, tools TEXT NOT NULL DEFAULT '[]',
  enabled INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE plugins (
  name TEXT PRIMARY KEY, version TEXT NOT NULL, path TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 0, capabilities TEXT NOT NULL DEFAULT '[]',
  loaded_at TEXT
);
CREATE TABLE settings_kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);