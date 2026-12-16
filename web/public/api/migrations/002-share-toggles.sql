-- Sync2Stuff toggles per kind of data (heart rate, Body Battery, stress, location).
-- Safe to run again: every step checks first.
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS heart_rate   TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS body_battery TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS stress       TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS location     TINYINT(1) NOT NULL DEFAULT 0;
