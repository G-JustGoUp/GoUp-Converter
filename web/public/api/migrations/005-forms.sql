-- The forms on the site: JustGoUp region requests (/justgoup/request-region/), ideas (/idea/), contact (/contact/),
-- all sent to POST /api/form. A second request for the same region adds to its row (asks + 1).
-- Safe to run again: every step checks first.
CREATE TABLE IF NOT EXISTS region_requests (
  id           INT UNSIGNED  NOT NULL AUTO_INCREMENT PRIMARY KEY,
  region       VARCHAR(120)  NOT NULL,              -- as first typed, e.g. "Lisbon, Portugal"
  region_key   VARCHAR(120)  NOT NULL,              -- lower case, letters and digits only: finds repeats
  gyms         TEXT          NOT NULL,              -- gym names and links, from every request for it
  emails       TEXT          NULL,                  -- optional, to say when it's added; deleted with the row
  asks         SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  status       VARCHAR(12)   NOT NULL DEFAULT 'new', -- new, added or declined: set by hand
  created      DATETIME      NOT NULL,
  last_ask     DATETIME      NOT NULL,
  INDEX region_key (region_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Rate limit: requests per visitor per day. The visitor is a keyed hash of the IP address and the day, so it
-- can't be turned back into an IP or linked across days; rows are deleted the next day (cron.php).
CREATE TABLE IF NOT EXISTS request_limits (
  ip_hash      CHAR(64)      NOT NULL,
  day          DATE          NOT NULL,
  n            SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (ip_hash, day)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Ideas and contact messages (also emailed to ideas@ and admin@). Deleted 12 months after they were sent.
CREATE TABLE IF NOT EXISTS messages (
  id           INT UNSIGNED  NOT NULL AUTO_INCREMENT PRIMARY KEY,
  kind         VARCHAR(12)   NOT NULL,              -- idea or contact
  text         TEXT          NOT NULL,
  email        VARCHAR(200)  NULL,
  created      DATETIME      NOT NULL,
  INDEX created (created)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
