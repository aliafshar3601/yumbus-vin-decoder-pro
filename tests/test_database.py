import json

from database import get_vehicle, init_db, save_vehicle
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
