import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from models import Vehicle

SCHEMA = """
CREATE TABLE IF NOT EXISTS vehicle_vin_decodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vin TEXT NOT NULL UNIQUE,
    year TEXT,
    make TEXT,
    model TEXT,
    style TEXT,
    body_class TEXT,
    trim TEXT,
    series TEXT,
    raw_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vehicle_market_listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    decoded_vehicle_id INTEGER NOT NULL,
    listing_vin TEXT,
    title TEXT,
    year INTEGER,
    make TEXT,
    model TEXT,
    trim TEXT,
    price REAL,
    mileage INTEGER,
    dealer_name TEXT,
    city TEXT,
    state TEXT,
    distance REAL,
    listing_url TEXT,
    source TEXT NOT NULL,
    raw_json TEXT,
    fetched_at TEXT NOT NULL,
    FOREIGN KEY(decoded_vehicle_id) REFERENCES vehicle_vin_decodes(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_market_vehicle ON vehicle_market_listings(decoded_vehicle_id);
CREATE INDEX IF NOT EXISTS idx_market_vin ON vehicle_market_listings(listing_vin);
CREATE INDEX IF NOT EXISTS idx_market_price ON vehicle_market_listings(price);
CREATE INDEX IF NOT EXISTS idx_market_fetched ON vehicle_market_listings(fetched_at);
"""

def _connect(database_path: str) -> sqlite3.Connection:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def init_db(database_path: str) -> None:
    with _connect(database_path) as connection:
        connection.executescript(SCHEMA)

def save_vehicle(database_path: str, vehicle: Vehicle) -> int:
    timestamp = datetime.now(UTC).isoformat()
    values = (vehicle.vin, vehicle.year, vehicle.make, vehicle.model, vehicle.style,
              vehicle.body_class, vehicle.trim, vehicle.series,
              json.dumps(vehicle.raw_json), timestamp, timestamp)
    sql = """
        INSERT INTO vehicle_vin_decodes
        (vin, year, make, model, style, body_class, trim, series, raw_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(vin) DO UPDATE SET year=excluded.year, make=excluded.make,
        model=excluded.model, style=excluded.style, body_class=excluded.body_class,
        trim=excluded.trim, series=excluded.series, raw_json=excluded.raw_json,
        updated_at=excluded.updated_at
    """
    with _connect(database_path) as connection:
        connection.execute(sql, values)
        row = connection.execute(
            "SELECT id FROM vehicle_vin_decodes WHERE vin = ?", (vehicle.vin,)
        ).fetchone()
        return int(row["id"])

def get_vehicle(database_path: str, vin: str) -> dict | None:
    with _connect(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM vehicle_vin_decodes WHERE vin = ?", (vin,)
        ).fetchone()
    return dict(row) if row else None

def get_vehicle_by_id(database_path: str, vehicle_id: int) -> dict | None:
    with _connect(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM vehicle_vin_decodes WHERE id = ?", (vehicle_id,)
        ).fetchone()
    return dict(row) if row else None

def replace_market_listings(database_path: str, decoded_vehicle_id: int,
                            listings: list[dict]) -> None:
    fetched_at = datetime.now(UTC).isoformat()
    sql = """
        INSERT INTO vehicle_market_listings
        (decoded_vehicle_id, listing_vin, title, year, make, model, trim, price,
         mileage, dealer_name, city, state, distance, listing_url, source,
         raw_json, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    with _connect(database_path) as connection:
        connection.execute(
            "DELETE FROM vehicle_market_listings WHERE decoded_vehicle_id = ?",
            (decoded_vehicle_id,),
        )
        for listing in listings:
            browser_listing = {key: value for key, value in listing.items()
                               if not key.startswith("_")}
            raw = listing.get("_raw", browser_listing)
            connection.execute(sql, (
                decoded_vehicle_id, listing.get("vin"), listing.get("title"),
                listing.get("year"), listing.get("make"), listing.get("model"),
                listing.get("trim"), listing.get("price"), listing.get("mileage"),
                listing.get("dealer"), listing.get("city"), listing.get("state"),
                listing.get("distance"), listing.get("link"),
                listing.get("source") or "MarketCheck",
                json.dumps(raw, default=str), fetched_at,
            ))

def get_market_listings(database_path: str, decoded_vehicle_id: int,
                        limit: int = 5) -> list[dict]:
    safe_limit = min(5, max(0, int(limit)))
    with _connect(database_path) as connection:
        rows = connection.execute("""
            SELECT title, price, mileage, listing_vin AS vin, year, make, model,
                   trim, dealer_name AS dealer, city, state, distance,
                   listing_url AS link, source
            FROM vehicle_market_listings
            WHERE decoded_vehicle_id = ?
            ORDER BY price ASC, mileage ASC, title COLLATE NOCASE ASC
            LIMIT ?
        """, (decoded_vehicle_id, safe_limit)).fetchall()
    return [dict(row) for row in rows]
