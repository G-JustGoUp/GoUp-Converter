-- GoUp Converter shares: one row per "Share anonymised data" click
CREATE TABLE IF NOT EXISTS shares (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  received TEXT NOT NULL,      -- day only (YYYY-MM-DD)
  app TEXT NOT NULL,           -- JustGoUp version
  watch TEXT NOT NULL,         -- watch model
  sessions INTEGER NOT NULL,
  body TEXT NOT NULL,          -- the shared JSON, as sent
  exported TEXT                -- day it was first exported for analysis; NULL = new
);

-- JustGoHigher (rope climbing) shares: the same columns, its own table (each sport apart)
CREATE TABLE IF NOT EXISTS climb_shares (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  received TEXT NOT NULL,
  app TEXT NOT NULL,           -- JustGoHigher version
  watch TEXT NOT NULL,
  sessions INTEGER NOT NULL,
  body TEXT NOT NULL,
  exported TEXT
);
