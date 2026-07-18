import pytest

from decoder import DecodeError, extract_vehicle_data, normalize_vin, validate_vin

def test_normalize_vin():
    assert normalize_vin(" 1hg-cm82633a004352! ") == "1HGCM82633A004352"
    assert normalize_vin("IOQ") == ""

@pytest.mark.parametrize("vin", ["1HGCM82633A004352", "5YJ3E1EA7KF317000"])
def test_valid_vins(vin):
    assert validate_vin(vin) == (True, None)

@pytest.mark.parametrize("vin", ["SHORT", "1HGCM82633A00435I", "1hgcm82633a004352", "1HGCM82633A00435-"])
def test_invalid_vins(vin):
    assert validate_vin(vin)[0] is False

def test_extract_and_style_priority():
    payload = {"Results": [{"VIN":"1HGCM82633A004352", "ModelYear":"2003", "Make":"HONDA",
        "Model":"Accord", "Trim":"EX", "Series":"Premium", "BodyClass":"Sedan/Saloon"}]}
    vehicle = extract_vehicle_data(payload)
    assert (vehicle.year, vehicle.make, vehicle.style) == ("2003", "HONDA", "EX")

def test_style_fallbacks():
    assert extract_vehicle_data({"Results":[{"Series":"LX", "BodyClass":"Sedan"}]}, "VIN").style == "LX"
    assert extract_vehicle_data({"Results":[{"BodyClass":"Sedan"}]}, "VIN").style == "Sedan"

def test_malformed_payload():
    with pytest.raises(DecodeError):
        extract_vehicle_data({"Results": []})

from decoder import safe_int,safe_float,group_specifications
@pytest.mark.parametrize("value,expected",[("4",4),(4.0,4),("4.5",None),("",None),("Not Applicable",None),(True,None)])
def test_safe_integer(value,expected):assert safe_int(value)==expected
@pytest.mark.parametrize("value,expected",[("3.5",3.5),("",None),("Not Applicable",None),("bad",None),(True,None)])
def test_safe_float(value,expected):assert safe_float(value)==expected
def test_expanded_extraction_and_groups():
    v=extract_vehicle_data({"Results":[{"VIN":"X","ModelYear":"2020","Make":"Honda","Model":"Accord","Manufacturer":"Honda Motor","Doors":"4","EngineHP":"252.5","FuelTypePrimary":"Gasoline","PlantCountry":"USA"}]})
    assert v.doors==4 and v.engine_hp==252.5 and v.manufacturer=="Honda Motor"
    groups=group_specifications(v);assert "powertrain" in groups and "electric" not in groups
