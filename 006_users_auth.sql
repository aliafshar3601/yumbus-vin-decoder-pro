-- Phase 5: User authentication and account management

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_verified INTEGER NOT NULL DEFAULT 0,
    verification_token TEXT UNIQUE,
    verification_token_expires_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_verification_token ON users(verification_token);

-- Add user_id to vehicle_vin_decodes to link vehicles to users
-- Make it nullable for backward compatibility with existing public vehicles
ALTER TABLE vehicle_vin_decodes ADD COLUMN user_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_vehicle_user ON vehicle_vin_decodes(user_id);

-- Add foreign key constraint (note: SQLite doesn't alter foreign keys easily, so we'll handle via app logic)
-- ALTER TABLE vehicle_vin_decodes ADD FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE;
