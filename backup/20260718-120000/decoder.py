import re
from typing import Any

import requests
from models import Vehicle

VPIC_URL = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json"
VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")

class DecodeError(RuntimeError):
    """Raised when vPIC cannot provide a usable response."""

def normalize_vin(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"[^A-HJ-NPR-Z0-9]", "", str(value).upper())

def validate_vin(vin: Any) -> tuple[bool, str | None]:
    if not isinstance(vin, str):
        return False, "VIN must be a string."
    if len(vin) != 17:
        return False, "VIN must be exactly 17 characters."
    if vin != vin.upper():
        return False, "VIN must be uppercase."
    if any(character in vin for character in "IOQ"):
        return False, "VIN cannot contain I, O, or Q."
    if not VIN_PATTERN.fullmatch(vin):
        return False, "VIN contains invalid characters."
    return True, None

def extract_vehicle_data(payload: dict[str, Any], vin: str | None = None) -> Vehicle:
    if not isinstance(payload, dict):
        raise DecodeError("NHTSA returned an unexpected response.")
    results = payload.get("Results")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        raise DecodeError("NHTSA returned an unexpected response.")
    item = results[0]
    def field(name: str) -> str:
        return str(item.get(name) or "").strip()
    trim, series, body_class = field("Trim"), field("Series"), field("BodyClass")
    return Vehicle(vin=vin or field("VIN"), year=field("ModelYear"), make=field("Make"),
                   model=field("Model"), trim=trim, series=series, body_class=body_class,
                   style=trim or series or body_class, raw_json=payload)

def decode_vin(vin: str, timeout: float = 10) -> Vehicle:
    try:
        response = requests.get(VPIC_URL.format(vin=vin), timeout=timeout)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise DecodeError("The NHTSA VIN service is temporarily unavailable.") from exc
    vehicle = extract_vehicle_data(payload, vin)
    if not any((vehicle.year, vehicle.make, vehicle.model)):
        message = str(payload.get("Results", [{}])[0].get("ErrorText") or "").strip()
        raise DecodeError(message or "No vehicle data was found for this VIN.")
    return vehicle
