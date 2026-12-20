PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS universities (
  id               INTEGER PRIMARY KEY,
  name             TEXT NOT NULL,
  country          TEXT NOT NULL,
  city             TEXT,
  domain           TEXT NOT NULL,            -- e.g. tu-berlin.de
  program          TEXT NOT NULL,            -- exact programme name
  degree_level     TEXT NOT NULL CHECK (degree_level IN ('bachelor','master','phd','postdoc')),
  funding_scheme   TEXT NOT NULL,            -- e.g. 'DAAD EPOS', 'Graduate Assistantship'
  funding_url      TEXT,
  deadline         TEXT,                     -- ISO date, e.g. 2027-01-15
  research_area    TEXT,                     -- specific lab / topic / group
  coordinator_name TEXT,                     -- a real named person, if the site publishes one
  coordinator_title TEXT,
  is_open          INTEGER NOT NULL DEFAULT 1,
  UNIQUE (name, program)
);

CREATE TABLE IF NOT EXISTS contacts (
  id          INTEGER PRIMARY KEY,
  university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
  email       TEXT NOT NULL,
  full_name   TEXT,
  role        TEXT,                          -- admissions | graduate coordinator | professor
  source_url  TEXT NOT NULL,                 -- where you found this address. required.
  verified_at TEXT,                          -- when you confirmed it is real
  status      TEXT NOT NULL DEFAULT 'active'
              CHECK (status IN ('active','bounced','unsubscribed','complained')),
  UNIQUE (email)
);

CREATE TABLE IF NOT EXISTS messages (
  id            INTEGER PRIMARY KEY,
  university_id INTEGER NOT NULL REFERENCES universities(id) ON DELETE CASCADE,
  contact_id    INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
  subject       TEXT,
  body          TEXT,
  status        TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft','needs_manual','approved','sent','rejected','failed')),
  completeness  INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL DEFAULT (datetime('now')),
  approved_at   TEXT,
  sent_at       TEXT,
  provider_id   TEXT
);

CREATE TABLE IF NOT EXISTS sends (
  id         INTEGER PRIMARY KEY,
  message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
  day        TEXT NOT NULL,                  -- YYYY-MM-DD
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS suppressions (
  email      TEXT PRIMARY KEY,
  reason     TEXT NOT NULL,                  -- bounce | complaint | unsubscribe
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE INDEX IF NOT EXISTS idx_messages_status ON messages(status);
CREATE INDEX IF NOT EXISTS idx_sends_day       ON sends(day);

-- one outbound message per institution, ever. no double-hitting a school.
CREATE UNIQUE INDEX IF NOT EXISTS uq_one_sent_per_uni
  ON messages(university_id) WHERE status = 'sent';