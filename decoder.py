import re
from typing import Any
import requests
from models import Vehicle

VPIC_URL = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json"
VIN_PATTERN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
EMPTY_VALUES = {"", "not applicable", "n/a", "null", "none", "unknown"}

class DecodeError(RuntimeError):
    """Raised when vPIC cannot provide a usable response."""

def safe_text(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list, tuple, bool)): return None
    text = str(value).strip()
    return None if text.casefold() in EMPTY_VALUES else text

def safe_int(value: Any) -> int | None:
    if isinstance(value, bool): return None
    text = safe_text(value)
    try:
        number = float(text.replace(",", "")) if text is not None else None
        return int(number) if number is not None and number.is_integer() else None
    except (ValueError, TypeError, OverflowError): return None

def safe_float(value: Any) -> float | None:
    if isinstance(value, bool): return None
    text = safe_text(value)
    try:
        number = float(text.replace(",", "")) if text is not None else None
        return number if number is not None and number == number and abs(number) != float("inf") else None
    except (ValueError, TypeError, OverflowError): return None

def normalize_vin(value: Any) -> str:
    if value is None: return ""
    return re.sub(r"[^A-HJ-NPR-Z0-9]", "", str(value).upper())

def validate_vin(vin: Any) -> tuple[bool, str | None]:
    if not isinstance(vin, str): return False, "VIN must be a string."
    if len(vin) != 17: return False, "VIN must be exactly 17 characters."
    if vin != vin.upper(): return False, "VIN must be uppercase."
    if any(c in vin for c in "IOQ"): return False, "VIN cannot contain I, O, or Q."
    if not VIN_PATTERN.fullmatch(vin): return False, "VIN contains invalid characters."
    return True, None

SPECIFICATION_GROUPS = {
 "identity": ("vin","year","make","model","trim","series","manufacturer"),
 "body": ("vehicle_type","body_class","doors","cab_type","bed_type","bed_length_inches","wheel_base"),
 "powertrain": ("engine_cylinders","displacement_l","engine_hp","engine_model","transmission_style","transmission_speeds","drive_type","fuel_type_primary","fuel_type_secondary"),
 "electric": ("electrification_level","battery_type","charger_level"),
 "manufacturing": ("plant_city","plant_state","plant_country","destination_market"),
 "other": ("gross_vehicle_weight_rating","nhtsa_error_code","nhtsa_error_text"),
}

def group_specifications(vehicle: Vehicle | dict[str, Any]) -> dict[str, dict[str, Any]]:
    data = vehicle.to_dict() if isinstance(vehicle, Vehicle) else vehicle
    return {group:{key:data.get(key) for key in keys if data.get(key) not in (None,"")}
            for group,keys in SPECIFICATION_GROUPS.items()
            if any(data.get(key) not in (None,"") for key in keys)}

def extract_vehicle_data(payload: dict[str, Any], vin: str | None = None) -> Vehicle:
    if not isinstance(payload, dict): raise DecodeError("NHTSA returned an unexpected response.")
    results = payload.get("Results")
    if not isinstance(results,list) or not results or not isinstance(results[0],dict):
        raise DecodeError("NHTSA returned an unexpected response.")
    x=results[0]
    f=lambda key: safe_text(x.get(key)) or ""
    trim,series,body=f("Trim"),f("Series"),f("BodyClass")
    return Vehicle(vin=vin or f("VIN"),year=f("ModelYear"),make=f("Make"),model=f("Model"),
      trim=trim,series=series,body_class=body,style=trim or series or body,raw_json=payload,
      manufacturer=safe_text(x.get("Manufacturer")),vehicle_type=safe_text(x.get("VehicleType")),
      doors=safe_int(x.get("Doors")),drive_type=safe_text(x.get("DriveType")),
      fuel_type_primary=safe_text(x.get("FuelTypePrimary")),fuel_type_secondary=safe_text(x.get("FuelTypeSecondary")),
      engine_cylinders=safe_int(x.get("EngineCylinders")),displacement_l=safe_float(x.get("DisplacementL")),
      engine_hp=safe_float(x.get("EngineHP")),engine_model=safe_text(x.get("EngineModel")),
      transmission_style=safe_text(x.get("TransmissionStyle")),transmission_speeds=safe_int(x.get("TransmissionSpeeds")),
      electrification_level=safe_text(x.get("ElectrificationLevel")),battery_type=safe_text(x.get("BatteryType")),
      charger_level=safe_text(x.get("ChargerLevel")),gross_vehicle_weight_rating=safe_text(x.get("GrossVehicleWeightRatingFrom") or x.get("GVWR")),
      wheel_base=safe_float(x.get("WheelBaseShort") or x.get("WheelBaseLong")),cab_type=safe_text(x.get("CabType")),
      bed_type=safe_text(x.get("BedType")),bed_length_inches=safe_float(x.get("BedLengthIN")),
      plant_city=safe_text(x.get("PlantCity")),plant_state=safe_text(x.get("PlantState")),
      plant_country=safe_text(x.get("PlantCountry")),destination_market=safe_text(x.get("DestinationMarket")),
      nhtsa_error_code=safe_text(x.get("ErrorCode")),nhtsa_error_text=safe_text(x.get("ErrorText")))

def decode_vin(vin: str, timeout: float = 10) -> Vehicle:
    try:
        response=requests.get(VPIC_URL.format(vin=vin),timeout=timeout); response.raise_for_status(); payload=response.json()
    except (requests.RequestException,ValueError) as exc:
        raise DecodeError("The NHTSA VIN service is temporarily unavailable.") from exc
    vehicle=extract_vehicle_data(payload,vin)
    if not any((vehicle.year,vehicle.make,vehicle.model)):
        raise DecodeError(vehicle.nhtsa_error_text or "No vehicle data was found for this VIN.")
    return vehicle
