-- One-time sign-in links (replaces the old permanent view token).
-- Safe to run again: every step checks first.
ALTER TABLE users DROP COLUMN IF EXISTS view_hash;

CREATE TABLE IF NOT EXISTS login_codes (
  code_hash    CHAR(64)  NOT NULL PRIMARY KEY,
  sync_id      CHAR(32)  NOT NULL,
  expires      DATETIME  NOT NULL,
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS web_sessions (
  id_hash      CHAR(64)  NOT NULL PRIMARY KEY,
  sync_id      CHAR(32)  NOT NULL,
  expires      DATETIME  NOT NULL,
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
