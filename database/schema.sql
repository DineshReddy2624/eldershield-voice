-- ElderShield Voice Initial Database Schema (SQLite / PostgreSQL compatible)

CREATE TABLE IF NOT EXISTS demo_profiles (
    id INTEGER PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'elder',
    preferred_language VARCHAR(16) NOT NULL DEFAULT 'en',
    status_note VARCHAR(255) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
