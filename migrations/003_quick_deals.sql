CREATE TABLE IF NOT EXISTS prospects(
 id INTEGER PRIMARY KEY AUTOINCREMENT, first_name TEXT, last_name TEXT, company_name TEXT,
 phone TEXT, mobile TEXT, email TEXT, street_address TEXT, address_line_2 TEXT, city TEXT,
 state TEXT, zip_code TEXT, notes TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_prospects_last_name ON prospects(last_name);
CREATE INDEX IF NOT EXISTS idx_prospects_email ON prospects(email);
CREATE TABLE IF NOT EXISTS quick_deals(
 id INTEGER PRIMARY KEY AUTOINCREMENT, prospect_id INTEGER, vehicle_id INTEGER,
 idempotency_key TEXT NOT NULL UNIQUE, vin_snapshot TEXT, year_snapshot TEXT, make_snapshot TEXT,
 model_snapshot TEXT, trim_snapshot TEXT, decoded_success INTEGER NOT NULL DEFAULT 0,
 raw_decode_data TEXT, cash_price_cents INTEGER NOT NULL, cash_down_payment_cents INTEGER NOT NULL,
 trade_in_credit_cents INTEGER NOT NULL DEFAULT 0, payoff_balance_cents INTEGER NOT NULL DEFAULT 0,
 accessories_cents INTEGER NOT NULL DEFAULT 0, dmv_fees_cents INTEGER NOT NULL DEFAULT 0,
 sales_tax_rate NUMERIC NOT NULL DEFAULT 0, include_sales_tax INTEGER NOT NULL DEFAULT 0,
 sales_tax_amount_cents INTEGER NOT NULL DEFAULT 0, amount_financed_cents INTEGER NOT NULL,
 apr NUMERIC NOT NULL, loan_term_months INTEGER NOT NULL,
 estimated_monthly_payment_cents INTEGER NOT NULL, total_of_payments_cents INTEGER NOT NULL,
 total_interest_paid_cents INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 FOREIGN KEY(prospect_id) REFERENCES prospects(id) ON DELETE SET NULL,
 FOREIGN KEY(vehicle_id) REFERENCES vehicle_vin_decodes(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_quick_deals_vin ON quick_deals(vin_snapshot);
CREATE INDEX IF NOT EXISTS idx_quick_deals_vehicle ON quick_deals(vehicle_id);
CREATE INDEX IF NOT EXISTS idx_quick_deals_created ON quick_deals(created_at);
