import json

import sqlite3

from database import (get_market_listings, get_vehicle, init_db,
                      replace_market_listings, save_vehicle)
from models import Vehicle

def vehicle(make="HONDA"):
    return Vehicle(vin="1HGCM82633A004352", year="2003", make=make, model="Accord", style="EX",
                   body_class="Sedan/Saloon", trim="EX", series="", raw_json={"source":"test"})

def test_insert_and_update_vehicle(tmp_path):
    path = str(tmp_path / "nested" / "test.db")
    init_db(path)
    first_id = save_vehicle(path, vehicle())
    first = get_vehicle(path, vehicle().vin)
    second_id = save_vehicle(path, vehicle("ACURA"))
    updated = get_vehicle(path, vehicle().vin)
    assert first_id == second_id
    assert updated["make"] == "ACURA"
    assert first["created_at"] == updated["created_at"]
    assert json.loads(updated["raw_json"]) == {"source":"test"}
    assert updated["updated_at"] >= first["updated_at"]

def test_market_table_initialization(tmp_path):
    path = str(tmp_path / "market.db"); init_db(path)
    with sqlite3.connect(path) as connection:
        table = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='vehicle_market_listings'").fetchone()
        indexes = connection.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='vehicle_market_listings'").fetchall()
    assert table and len(indexes) == 4

def test_replace_and_retrieve_market_listings(tmp_path):
    path = str(tmp_path / "market.db"); init_db(path); vehicle_id = save_vehicle(path, vehicle())
    first = [{"title":"Expensive", "price":12000, "mileage":50000, "vin":"A", "source":"MarketCheck"}]
    replace_market_listings(path, vehicle_id, first)
    replace_market_listings(path, vehicle_id, [{"title":"Affordable", "price":8000, "mileage":60000, "vin":"B", "source":"MarketCheck"}])
    saved = get_market_listings(path, vehicle_id)
    assert len(saved) == 1 and saved[0]["vin"] == "B" and "raw_json" not in saved[0]

def test_phase2_migration_is_idempotent_and_preserves_data(tmp_path):
    path=str(tmp_path/"old.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE vehicle_vin_decodes(id INTEGER PRIMARY KEY AUTOINCREMENT,vin TEXT NOT NULL UNIQUE,year TEXT,make TEXT,model TEXT,style TEXT,body_class TEXT,trim TEXT,series TEXT,raw_json TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)")
        c.execute("CREATE TABLE vehicle_market_listings(id INTEGER PRIMARY KEY AUTOINCREMENT,decoded_vehicle_id INTEGER NOT NULL,listing_vin TEXT,title TEXT,year INTEGER,make TEXT,model TEXT,trim TEXT,price REAL,mileage INTEGER,dealer_name TEXT,city TEXT,state TEXT,distance REAL,listing_url TEXT,source TEXT NOT NULL,raw_json TEXT,fetched_at TEXT NOT NULL)")
        c.execute("INSERT INTO vehicle_vin_decodes(vin,raw_json,created_at,updated_at) VALUES('OLD','{}','x','x')")
    init_db(path);init_db(path)
    with sqlite3.connect(path) as c:
        vehicle_columns={x[1] for x in c.execute("PRAGMA table_info(vehicle_vin_decodes)")};market_columns={x[1] for x in c.execute("PRAGMA table_info(vehicle_market_listings)")};tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")};count=c.execute("SELECT COUNT(*) FROM vehicle_vin_decodes").fetchone()[0];migrations=c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
    assert count==1 and migrations==2 and {"manufacturer","engine_hp","nhtsa_error_text"}<=vehicle_columns
    assert "image_url" in market_columns and "vehicle_recalls" in tables
