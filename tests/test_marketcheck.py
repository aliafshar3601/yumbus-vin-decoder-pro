from unittest.mock import MagicMock, patch

import pytest
import requests

from marketcheck import search_similar_vehicles

def run_search(payload=None, error=None, status_error=None):
    response = MagicMock()
    response.json.return_value = payload
    if error:
        response.json.side_effect = error
    if status_error:
        response.raise_for_status.side_effect = status_error
    session = MagicMock()
    session.__enter__.return_value.get.return_value = response
    with patch("marketcheck.Config.MARKETCHECK_API_KEY", "test-placeholder"), \
         patch("marketcheck.requests.Session", return_value=session):
        result = search_similar_vehicles(2020, "Honda", "Accord", "91362", 200)
    return result, session

def raw(price=10000, vin="VIN1", url="https://dealer.example/car", **extra):
    item = {"heading":"2020 Honda Accord EX", "price":price, "miles":"42,000",
            "vin":vin, "vdp_url":url,
            "build":{"year":2020, "make":"Honda", "model":"Accord", "trim":"EX"},
            "dealer":{"name":"Example Motors", "city":"Los Angeles", "state":"CA"},
            "dist":23.4}
    item.update(extra)
    return item

def test_missing_key_skips_request():
    with patch("marketcheck.Config.MARKETCHECK_API_KEY", ""), patch("marketcheck.requests.Session") as session:
        result = search_similar_vehicles(2020, "Honda", "Accord", "91362", 200)
    assert result.status == "not_configured" and result.listings == []
    session.assert_not_called()

@pytest.mark.parametrize("year,make,model", [(0,"Honda","Accord"),(2020,"","Accord"),(2020,"Honda",None)])
def test_invalid_vehicle(year, make, model):
    assert search_similar_vehicles(year, make, model, "91362", 200).status == "invalid_vehicle"

@pytest.mark.parametrize("price,expected", [(10000,10000.0),(9999.5,9999.5),("$8,500",8500.0)])
def test_price_parsing_and_normalization(price, expected):
    result, _ = run_search({"listings":[raw(price=price)]})
    listing = result.listings[0]
    assert listing["price"] == expected and listing["mileage"] == 42000
    assert listing["source"] == "MarketCheck" and listing["distance"] == 23.4

def test_nested_dealer_location_extraction():
    item = raw(); item["dealer"] = {"name":"Nested Auto", "location":{"city":"Burbank", "state":"CA"}}
    result, _ = run_search({"listings":[item]})
    assert (result.listings[0]["dealer"], result.listings[0]["city"]) == ("Nested Auto", "Burbank")

@pytest.mark.parametrize("price", [0,-1,True,"call",None])
def test_invalid_prices_excluded(price):
    result, _ = run_search({"listings":[raw(price=price)]})
    assert result.status == "no_results"

def test_malformed_listing_does_not_break_others():
    result, _ = run_search({"listings":[None, {"price":{"bad":1}}, raw()]})
    assert result.status == "success" and len(result.listings) == 1

def test_duplicate_vins_removed():
    result, _ = run_search({"listings":[raw(price=9000), raw(price=8000, url="https://other.example")]})
    assert len(result.listings) == 1

def test_duplicate_urls_removed_without_vin():
    result, _ = run_search({"listings":[raw(vin=None), raw(price=11000, vin=None)]})
    assert len(result.listings) == 1

def test_sorted_and_limited_to_five():
    items = [raw(price=price, vin=f"VIN{price}", url=f"https://example.com/{price}") for price in range(12000, 5000, -1000)]
    result, _ = run_search({"listings":items})
    assert [item["price"] for item in result.listings] == [6000,7000,8000,9000,10000]

@pytest.mark.parametrize("error", [requests.Timeout(), requests.ConnectionError()])
def test_network_errors(error):
    session = MagicMock(); session.__enter__.return_value.get.side_effect = error
    with patch("marketcheck.Config.MARKETCHECK_API_KEY", "test-placeholder"), patch("marketcheck.requests.Session", return_value=session):
        result = search_similar_vehicles(2020,"Honda","Accord","91362",200)
    assert result.status == "service_error"

def test_non_2xx_response():
    result, _ = run_search({}, status_error=requests.HTTPError("401 secret-url"))
    assert result.status == "service_error" and "secret" not in result.message

def test_invalid_json():
    result, _ = run_search(error=ValueError("bad json"))
    assert result.status == "service_error"

def test_unexpected_response():
    result, _ = run_search({"unexpected":[]})
    assert result.status == "service_error"

def test_image_extraction_nested_and_deduped():
    item=raw();item["media"]={"photos":[{"url":"https://img.example/a.jpg"},"https://img.example/a.jpg","javascript:bad"]};item["thumbnail"]="https://img.example/b.jpg"
    result,_=run_search({"listings":[item]});assert result.listings[0]["image_urls"]==["https://img.example/a.jpg","https://img.example/b.jpg"]
def test_images_capped_and_optional():
    item=raw();item["photos"]=[f"https://img.example/{i}.jpg" for i in range(8)]
    result,_=run_search({"listings":[item]});assert len(result.listings[0]["image_urls"])==5
    plain,_=run_search({"listings":[raw()]});assert plain.listings[0]["image_url"] is None
