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
