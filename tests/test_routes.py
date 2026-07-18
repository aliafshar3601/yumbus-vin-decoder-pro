from unittest.mock import patch

import pytest
from app import create_app
from database import get_vehicle, replace_market_listings
from models import Vehicle
from marketcheck import MarketSearchResult

VIN = "1HGCM82633A004352"

@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE_PATH": str(tmp_path / "routes.db")})

@pytest.fixture
def client(app):
    return app.test_client()

@pytest.fixture(autouse=True)
def no_market_key():
    with patch("app.search_similar_vehicles", return_value=MarketSearchResult(
            "not_configured", "Add a MarketCheck API key to search live inventory.", [])):
        yield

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
    assert response.get_json()["market"]["status"] == "not_configured"
    mock_decode.assert_called_once_with(VIN)
    assert get_vehicle(app.config["DATABASE_PATH"], VIN)["model"] == "Accord"

def test_decode_service_error_is_safe(client):
    from decoder import DecodeError
    with patch("app.decode_vin", side_effect=DecodeError("Service unavailable.")):
        response = client.post("/api/decode", json={"vin":VIN})
    assert response.status_code == 502
    assert response.get_json() == {"error":"Service unavailable."}

def test_decode_survives_market_failure(client):
    with patch("app.decode_vin", return_value=decoded_vehicle()), \
         patch("app.search_similar_vehicles", return_value=MarketSearchResult("service_error", "Unavailable", [])):
        response = client.post("/api/decode", json={"vin":VIN})
    assert response.status_code == 200 and response.get_json()["vehicle"]["vin"] == VIN

def test_decode_returns_five_normalized_listings(client):
    listings = [{"title":f"Car {i}", "price":5000+i, "mileage":100000,
                 "vin":f"VIN{i}", "year":2003, "make":"Honda", "model":"Accord",
                 "trim":"EX", "dealer":"Dealer", "city":"LA", "state":"CA",
                 "distance":i, "link":"https://example.com/car", "source":"MarketCheck",
                 "_raw":{"secret_field":"server only"}} for i in range(5)]
    with patch("app.decode_vin", return_value=decoded_vehicle()), \
         patch("app.search_similar_vehicles", return_value=MarketSearchResult("success", "Five found", listings)):
        data = client.post("/api/decode", json={"vin":VIN}).get_json()
    assert len(data["market"]["listings"]) == 5 and data["market"]["cached"] is False
    assert "_raw" not in str(data) and "MARKETCHECK_API_KEY" not in str(data)

def test_existing_listings_preserved_and_returned_on_failure(app, client):
    with patch("app.decode_vin", return_value=decoded_vehicle()):
        first = client.post("/api/decode", json={"vin":VIN}).get_json()
    replace_market_listings(app.config["DATABASE_PATH"], first["vehicle"]["id"], [
        {"title":"Saved car", "price":7000, "vin":"CACHE1", "source":"MarketCheck"}
    ])
    with patch("app.decode_vin", return_value=decoded_vehicle()), \
         patch("app.search_similar_vehicles", return_value=MarketSearchResult("service_error", "Unavailable", [])):
        data = client.post("/api/decode", json={"vin":VIN}).get_json()
    assert data["market"]["cached"] is True
    assert data["market"]["listings"][0]["vin"] == "CACHE1"
