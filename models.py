from dataclasses import asdict, dataclass
from typing import Any

@dataclass(frozen=True)
class Vehicle:
    vin: str
    year: str
    make: str
    model: str
    trim: str
    series: str
    body_class: str
    style: str
    raw_json: dict[str, Any]
    manufacturer: str | None = None
    vehicle_type: str | None = None
    doors: int | None = None
    drive_type: str | None = None
    fuel_type_primary: str | None = None
    fuel_type_secondary: str | None = None
    engine_cylinders: int | None = None
    displacement_l: float | None = None
    engine_hp: float | None = None
    engine_model: str | None = None
    transmission_style: str | None = None
    transmission_speeds: int | None = None
    electrification_level: str | None = None
    battery_type: str | None = None
    charger_level: str | None = None
    gross_vehicle_weight_rating: str | None = None
    wheel_base: float | None = None
    cab_type: str | None = None
    bed_type: str | None = None
    bed_length_inches: float | None = None
    plant_city: str | None = None
    plant_state: str | None = None
    plant_country: str | None = None
    destination_market: str | None = None
    nhtsa_error_code: str | None = None
    nhtsa_error_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("raw_json")
        return data
