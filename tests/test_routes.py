from unittest.mock import patch

import pytest
from app import create_app
from database import get_vehicle
from models import Vehicle

VIN = "1HGCM82633A004352"

@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "routes.db")})

@pytest.fixture
def client(app):
    return app.test_client()

def decoded_vehicle():
    return Vehicle(vin=VIN, year="2003", make="HONDA", model="Accord", style="EX",
                   body_class="Sedan/Saloon", trim="EX", series="", raw_json={"Results":[]})

def test_index(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Yumbus VIN Decoder Pro" in response.data

def test_health(client):
    response = client.get("/health")
    assert response.get_json() == {"ok": True, "service": "Yumbus VIN Decoder Pro"}

def test_decode_requires_valid_vin(client):
    assert client.post("/api/decode", json={}).status_code == 400
    assert client.post("/api/decode", json={"vin":"invalid"}).status_code == 400

def test_decode_uses_mock_and_saves(app, client):
    with patch("app.decode_vin", return_value=decoded_vehicle()) as mock_decode:
        response = client.post("/api/decode", json={"vin":"1hgcm82633a004352"})
    assert response.status_code == 200
    assert response.get_json()["vehicle"]["make"] == "HONDA"
    mock_decode.assert_called_once_with(VIN)
    assert get_vehicle(app.config["DATABASE_PATH"], VIN)["model"] == "Accord"

def test_decode_service_error_is_safe(client):
    from decoder import DecodeError
    with patch("app.decode_vin", side_effect=DecodeError("Service unavailable.")):
        response = client.post("/api/decode", json={"vin":VIN})
    assert response.status_code == 502
    assert response.get_json() == {"error":"Service unavailable."}
