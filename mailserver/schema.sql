PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    user TEXT PRIMARY KEY,
    salt BLOB NOT NULL,
    password_hash BLOB NOT NULL,
    iterations INTEGER NOT NULL CHECK(iterations > 0)
);
-- Retain exact canonical content even when the recipient deletes the inbox row.
CREATE TABLE IF NOT EXISTS delivery_history (
    msg_id TEXT PRIMARY KEY,
    content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    msg_id TEXT PRIMARY KEY REFERENCES delivery_history(msg_id),
    recipient TEXT NOT NULL REFERENCES users(user),
    sender TEXT NOT NULL,
    destination TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    attachments TEXT NOT NULL DEFAULT '[]',
    is_read INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0, 1)),
    complete INTEGER NOT NULL DEFAULT 1 CHECK(complete IN (0, 1))
);
CREATE INDEX IF NOT EXISTS inbox_owner ON messages(recipient, complete);
