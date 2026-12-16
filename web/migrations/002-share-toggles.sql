-- Sync2Stuff toggles per kind of data (heart rate, Body Battery, stress, location). Run once, after 001.
ALTER TABLE users
  ADD COLUMN heart_rate   TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN body_battery TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN stress       TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN location     TINYINT(1) NOT NULL DEFAULT 0;
