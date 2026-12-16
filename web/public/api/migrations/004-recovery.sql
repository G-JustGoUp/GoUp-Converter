-- Sync2Stuff recovery codes (JustDashboards 0.3.7): the SHA-256 of the code that brings an account to a
-- new computer. Safe to run again: every step checks first.
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS recovery_hash CHAR(64) NULL,
  ADD UNIQUE INDEX IF NOT EXISTS recovery_hash (recovery_hash);
