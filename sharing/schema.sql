CREATE TABLE IF NOT EXISTS suggestions (
  id TEXT PRIMARY KEY,
  updated INTEGER NOT NULL,
  hits INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS recent ON suggestions(updated DESC, id);
