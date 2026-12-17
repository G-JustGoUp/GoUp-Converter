-- justdostuff.eu sync index (MariaDB). Run once in cPanel > phpMyAdmin > SQL.
-- The synced files themselves live in ~/jds-data/, outside public_html.

CREATE TABLE IF NOT EXISTS users (
  sync_id      CHAR(32)  NOT NULL PRIMARY KEY,   -- random, 128 bits, hex
  write_hash   CHAR(64)  NOT NULL,               -- SHA-256 of the write key (the key stays in the app)
  recovery_hash CHAR(64) NULL UNIQUE,            -- SHA-256 of the recovery code (new computer: POST /api/recover)
  consent      VARCHAR(16) NOT NULL,             -- privacy policy version agreed to
  heart_rate   TINYINT(1) NOT NULL DEFAULT 0,    -- Sync2Stuff toggles: 1 = the user shares this data
  body_battery TINYINT(1) NOT NULL DEFAULT 0,
  stress       TINYINT(1) NOT NULL DEFAULT 0,
  location     TINYINT(1) NOT NULL DEFAULT 0,
  atmospheric  TINYINT(1) NOT NULL DEFAULT 0,
  skin_temp    TINYINT(1) NOT NULL DEFAULT 0,
  created      DATE      NOT NULL,
  last_sync    DATE      NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS files (
  sync_id      CHAR(32)    NOT NULL,
  sport        VARCHAR(16) NOT NULL,             -- boulder, later climb, run
  session_id   VARCHAR(16) NOT NULL,
  kind         VARCHAR(8)  NOT NULL,             -- json, fit
  size         INT UNSIGNED NOT NULL,
  sha256       CHAR(64)    NOT NULL,
  session_date DATE        NOT NULL,
  uploaded     DATE        NOT NULL,
  PRIMARY KEY (sync_id, sport, session_id, kind),
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Deleted accounts: the day only, no data, so a deletion can be shown to have happened.
CREATE TABLE IF NOT EXISTS deletions (
  sync_id      CHAR(32)  NOT NULL,
  deleted      DATE      NOT NULL,
  reason       VARCHAR(16) NOT NULL              -- user, inactive
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- One-time codes the app asks for to open the web page; each works once, for 2 minutes.
CREATE TABLE IF NOT EXISTS login_codes (
  code_hash    CHAR(64)  NOT NULL PRIMARY KEY,   -- SHA-256 of the code
  sync_id      CHAR(32)  NOT NULL,
  expires      DATETIME  NOT NULL,
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Web sign-ins made from a code; the browser keeps only the random ID, in a cookie.
CREATE TABLE IF NOT EXISTS web_sessions (
  id_hash      CHAR(64)  NOT NULL PRIMARY KEY,   -- SHA-256 of the cookie's value
  sync_id      CHAR(32)  NOT NULL,
  expires      DATETIME  NOT NULL,
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Projects deleted on the web dashboards, until the app has applied the delete (migration 006).
CREATE TABLE IF NOT EXISTS project_deletes (
  sync_id      CHAR(32)    NOT NULL,
  project_id   CHAR(12)    NOT NULL,             -- the dashboards' project id (no place in it)
  sessions     TEXT        NOT NULL,             -- JSON list of the session ids with its tries
  deleted      DATE        NOT NULL,
  PRIMARY KEY (sync_id, project_id),
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
