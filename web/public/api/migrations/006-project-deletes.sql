-- Projects deleted on the web dashboards (JustDashboards 0.4.0): kept until the app has applied the delete
-- at its next Sync2Stuff backup (POST /api/project-deletes/done). Safe to run again.
CREATE TABLE IF NOT EXISTS project_deletes (
  sync_id      CHAR(32)    NOT NULL,
  project_id   CHAR(12)    NOT NULL,             -- the dashboards' project id (no place in it)
  sessions     TEXT        NOT NULL,             -- JSON list of the session ids with its tries
  deleted      DATE        NOT NULL,
  PRIMARY KEY (sync_id, project_id),
  FOREIGN KEY (sync_id) REFERENCES users (sync_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
