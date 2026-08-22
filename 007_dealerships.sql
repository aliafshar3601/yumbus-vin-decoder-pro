-- Phase 6: Dealership / Company Layer

-- Add unique constraint to prospects email for upsert support
CREATE UNIQUE INDEX IF NOT EXISTS idx_prospects_email_unique ON prospects(email) WHERE email IS NOT NULL AND email != '';

-- Dealerships table
CREATE TABLE IF NOT EXISTS dealerships (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    address TEXT,
    city TEXT,
    state TEXT,
    zip_code TEXT,
    phone TEXT,
    license_number TEXT,
    dms_id TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dealership_name ON dealerships(name);
CREATE INDEX IF NOT EXISTS idx_dealership_license ON dealerships(license_number);

-- Link users to a dealership; role: 'admin' or 'user'
ALTER TABLE users ADD COLUMN dealership_id INTEGER;
ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user';
CREATE INDEX IF NOT EXISTS idx_user_dealership ON users(dealership_id);

-- Link vehicles to a dealership (replaces user ownership)
ALTER TABLE vehicle_vin_decodes ADD COLUMN dealership_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_vehicle_dealership ON vehicle_vin_decodes(dealership_id);

-- Link prospects to a dealership
ALTER TABLE prospects ADD COLUMN dealership_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_prospect_dealership ON prospects(dealership_id);

-- Link quick_deals to a dealership and add full F&I fields
ALTER TABLE quick_deals ADD COLUMN dealership_id INTEGER;
ALTER TABLE quick_deals ADD COLUMN deal_type TEXT NOT NULL DEFAULT 'finance';
ALTER TABLE quick_deals ADD COLUMN lender_name TEXT;
ALTER TABLE quick_deals ADD COLUMN front_end_gross_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE quick_deals ADD COLUMN back_end_gross_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE quick_deals ADD COLUMN gap_insurance_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE quick_deals ADD COLUMN extended_warranty_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE quick_deals ADD COLUMN dealer_fee_cents INTEGER NOT NULL DEFAULT 0;
ALTER TABLE quick_deals ADD COLUMN created_by_user_id INTEGER;
CREATE INDEX IF NOT EXISTS idx_quick_deals_dealership ON quick_deals(dealership_id);
CREATE INDEX IF NOT EXISTS idx_quick_deals_user ON quick_deals(created_by_user_id);
