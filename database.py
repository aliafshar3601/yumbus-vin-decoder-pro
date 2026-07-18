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
)
"""

def _connect(database_path: str) -> sqlite3.Connection:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection

def init_db(database_path: str) -> None:
    with _connect(database_path) as connection:
        connection.execute(SCHEMA)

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
