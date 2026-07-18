from unittest.mock import patch
import pytest
from app import create_app
from database import save_vehicle
from models import Vehicle
from recalls import RecallSearchResult
VIN="1HGCM82633A004352"
@pytest.fixture
def app(tmp_path):return create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"h.db")})
@pytest.fixture
def client(app):return app.test_client()
def add(app,vin=VIN,make="HONDA",year="2003",model="Accord"):
    return save_vehicle(app.config["DATABASE_PATH"],Vehicle(vin,year,make,model,"EX","Series","Sedan","EX",{}))
def test_history_loads(client):assert client.get("/history").status_code==200
def test_search_filters(app,client):
    add(app);assert VIN.encode() in client.get("/history?q=1HG").data
    assert b"HONDA" in client.get("/history?q=Accord").data
    assert VIN.encode() in client.get("/history?make=HONDA&year=2003").data
def test_sort_pagination_and_cap(app,client):
    add(app);data=client.get("/api/vehicles?sort=year_desc&page=bad&per_page=999").get_json()
    assert data["pagination"]["page"]==1 and data["pagination"]["per_page"]==100
def test_detail_and_missing(app,client):
    vehicle_id=add(app);assert client.get(f"/vehicles/{vehicle_id}").status_code==200
    assert client.get("/vehicles/999").status_code==404 and client.get("/api/vehicles/999").status_code==404
def test_api_has_no_raw_json(app,client):
    vehicle_id=add(app);assert "raw_json" not in str(client.get(f"/api/vehicles/{vehicle_id}").get_json())
def test_exports_routes(app,client):
    vehicle_id=add(app);assert "attachment" in client.get(f"/api/vehicles/{vehicle_id}/export.csv").headers["Content-Disposition"]
    assert client.get(f"/api/vehicles/{vehicle_id}/export.json").status_code==200
    assert client.get("/api/vehicles/999/export.csv").status_code==404
def test_recall_refresh(app,client):
    vehicle_id=add(app)
    found=RecallSearchResult("success","One safety recall was found.","year_make_model",[{"campaign_number":"A","source":"NHTSA"}])
    with patch("app.lookup_recalls",return_value=found):data=client.post(f"/api/vehicles/{vehicle_id}/recalls/refresh").get_json()
    assert data["recalls"]["items"][0]["campaign_number"]=="A"
