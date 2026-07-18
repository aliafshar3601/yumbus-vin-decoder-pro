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

    def to_dict(self) -> dict[str, str]:
        data = asdict(self)
        data.pop("raw_json")
        return data
