-- For a database made from the first schema.sql (before one-time sign-in links).
-- Run once in phpMyAdmin > SQL. Safe: no user data exists yet.
ALTER TABLE users DROP COLUMN view_hash;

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
