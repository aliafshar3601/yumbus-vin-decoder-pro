from unittest.mock import patch
import pytest
from app import create_app
from models import Vehicle
from database import save_vehicle
VIN="1HGCM82633A004352"
@pytest.fixture
def app(tmp_path):return create_app({"TESTING":True,"DATABASE_PATH":str(tmp_path/"v1.db"),"MARKET_PROVIDER":"none"})
@pytest.fixture
def client(app):return app.test_client()
def vehicle():return Vehicle(VIN,"2003","HONDA","Accord","EX","","Sedan","EX",{})
def test_factory_and_legacy(client):assert client.get("/").status_code==200 and client.get("/history").status_code==200
def test_request_ids(client):
    generated=client.get("/api/v1/health");assert generated.headers["X-Request-ID"] and generated.get_json()["request_id"]
    preserved=client.get("/api/v1/health",headers={"X-Request-ID":"safe-123"});assert preserved.headers["X-Request-ID"]=="safe-123"
    replaced=client.get("/api/v1/health",headers={"X-Request-ID":"x"*200});assert replaced.headers["X-Request-ID"]!="x"*200
def test_metadata_health_ready(client):
    assert client.get("/api/v1").get_json()["ok"] is True
    assert client.get("/api/v1/health").get_json()["data"]["status"]=="ok"
    assert client.get("/api/v1/readiness").status_code==200
@pytest.mark.parametrize("payload,code",[(None,"invalid_json"),([],"invalid_json"),({"vin":"bad"},"invalid_vin")])
def test_decode_validation(client,payload,code):
    response=client.post("/api/v1/decode",json=payload) if payload is not None else client.post("/api/v1/decode",data="x",content_type="application/json")
    assert response.status_code==400 and response.get_json()["error"]["code"]==code
def test_decode_new_then_existing(app,client):
    with patch("services.decode_vin",return_value=vehicle()):
        first=client.post("/api/v1/decode",json={"vin":VIN,"options":{"enqueue_refresh":False}})
    second=client.post("/api/v1/decode",json={"vin":VIN,"options":{"enqueue_refresh":False}})
    assert first.status_code==201 and second.status_code==200 and second.get_json()["ok"]
def test_vehicle_endpoints(app,client):
    vehicle_id=save_vehicle(app.config["DATABASE_PATH"],vehicle())
    assert client.get("/api/v1/vehicles").status_code==200
    assert client.get(f"/api/v1/vehicles/{vehicle_id}").status_code==200
    assert client.get(f"/api/v1/vins/{VIN}").status_code==200
    assert client.get("/api/v1/vehicles/999").status_code==404
    assert "raw_json" not in client.get(f"/api/v1/vehicles/{vehicle_id}").text
def test_refresh_modes(app,client):
    vehicle_id=save_vehicle(app.config["DATABASE_PATH"],vehicle())
    queued=client.post(f"/api/v1/vehicles/{vehicle_id}/refresh",json={"market":True,"recalls":False,"mode":"enqueue"})
    assert queued.get_json()["data"]["jobs"][0]["type"]=="market_refresh"
    assert client.post(f"/api/v1/vehicles/{vehicle_id}/refresh",json={"mode":"bad"}).status_code==400

def test_manual_process_limit_and_missing_job(client):
    with patch("api_v1.process_refresh_jobs",return_value={"claimed":0,"succeeded":0,"failed":0,"skipped":0}) as worker:
        response=client.post("/api/v1/jobs/process",json={"limit":999})
    worker.assert_called_once_with(client.application.config["DATABASE_PATH_RESOLVED"],50)
    assert response.status_code==200 and client.get("/api/v1/jobs/999").status_code==404
