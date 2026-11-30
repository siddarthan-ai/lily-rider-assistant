-- SQLite schema for LILY (Voice-First Rider Assistant)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customer_messages (
    id TEXT PRIMARY KEY,
    raw_command TEXT NOT NULL,
    detected_language TEXT NOT NULL DEFAULT 'en',
    delay_minutes INTEGER,
    reason TEXT,
    generated_message TEXT NOT NULL,
    rider_platform TEXT NOT NULL DEFAULT 'General',
    customer_label TEXT NOT NULL DEFAULT 'Current Customer',
    delivery_mode TEXT NOT NULL DEFAULT 'SIMULATED_LOCAL',
    delivery_status TEXT NOT NULL DEFAULT 'SIMULATED_DELIVERED',
    provider_note TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hazards (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    raw_command TEXT,
    latitude REAL,
    longitude REAL,
    landmark TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    confirmation_count INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    verification_label TEXT NOT NULL DEFAULT 'Unverified (1 rider report)'
);

CREATE INDEX IF NOT EXISTS idx_hazards_status_expires
    ON hazards(status, expires_at);

CREATE TABLE IF NOT EXISTS hazard_confirmations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hazard_id TEXT NOT NULL,
    confirmed_by TEXT NOT NULL DEFAULT 'Fellow Rider',
    note TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (hazard_id) REFERENCES hazards(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS activity_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    reference_id TEXT,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    metadata_json TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_activity_created_at
    ON activity_history(created_at DESC);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'simulated',
    reference_id TEXT,
    dedup_key TEXT UNIQUE,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_notifications_read_created
    ON notifications(is_read, created_at DESC);
