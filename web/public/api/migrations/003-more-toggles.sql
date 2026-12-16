-- Sync2Stuff toggles for Atmospheric Info (weather, air pressure) and skin temperature.
-- Safe to run again: every step checks first.
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS atmospheric TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS skin_temp   TINYINT(1) NOT NULL DEFAULT 0;
