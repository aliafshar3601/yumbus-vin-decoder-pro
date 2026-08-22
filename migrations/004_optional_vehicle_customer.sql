PRAGMA foreign_keys=OFF;
DROP INDEX IF EXISTS idx_prospects_last_name;
DROP INDEX IF EXISTS idx_prospects_email;
DROP INDEX IF EXISTS idx_quick_deals_vin;
DROP INDEX IF EXISTS idx_quick_deals_vehicle;
DROP INDEX IF EXISTS idx_quick_deals_created;
ALTER TABLE quick_deals RENAME TO quick_deals_v3;
ALTER TABLE prospects RENAME TO prospects_v3;
CREATE TABLE prospects(
 id INTEGER PRIMARY KEY AUTOINCREMENT, first_name TEXT, last_name TEXT, company_name TEXT,
 phone TEXT, mobile TEXT, email TEXT, street_address TEXT, address_line_2 TEXT, city TEXT,
 state TEXT, zip_code TEXT, notes TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE quick_deals(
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
INSERT INTO prospects(id,first_name,last_name,company_name,phone,email,street_address,address_line_2,city,state,zip_code,notes,created_at,updated_at)
 SELECT id,first_name,last_name,company_name,phone,email,street_address,address_line_2,city,state,zip_code,notes,created_at,updated_at FROM prospects_v3;
INSERT INTO quick_deals(id,prospect_id,vehicle_id,idempotency_key,vin_snapshot,year_snapshot,make_snapshot,model_snapshot,trim_snapshot,decoded_success,
 cash_price_cents,cash_down_payment_cents,trade_in_credit_cents,payoff_balance_cents,accessories_cents,dmv_fees_cents,sales_tax_rate,include_sales_tax,
 sales_tax_amount_cents,amount_financed_cents,apr,loan_term_months,estimated_monthly_payment_cents,total_of_payments_cents,total_interest_paid_cents,created_at,updated_at)
 SELECT id,prospect_id,vehicle_id,idempotency_key,vin_snapshot,year_snapshot,make_snapshot,model_snapshot,trim_snapshot,CASE WHEN vehicle_id IS NULL THEN 0 ELSE 1 END,
 cash_price_cents,cash_down_payment_cents,trade_in_credit_cents,payoff_balance_cents,accessories_cents,dmv_fees_cents,sales_tax_rate,include_sales_tax,
 sales_tax_amount_cents,amount_financed_cents,apr,loan_term_months,estimated_monthly_payment_cents,total_of_payments_cents,total_interest_paid_cents,created_at,updated_at FROM quick_deals_v3;
DROP TABLE quick_deals_v3;
DROP TABLE prospects_v3;
CREATE INDEX idx_prospects_last_name ON prospects(last_name);
CREATE INDEX idx_prospects_email ON prospects(email);
CREATE INDEX idx_quick_deals_vin ON quick_deals(vin_snapshot);
CREATE INDEX idx_quick_deals_vehicle ON quick_deals(vehicle_id);
CREATE INDEX idx_quick_deals_created ON quick_deals(created_at);
PRAGMA foreign_keys=ON;
