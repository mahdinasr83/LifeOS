-- Migration 0003: Add secure Argon2id-hashed account recovery options
ALTER TABLE users ADD COLUMN recovery_key_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN security_question TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN security_answer_hash TEXT NOT NULL DEFAULT '';
