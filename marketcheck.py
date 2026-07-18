from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests

from config import Config

MARKETCHECK_ACTIVE_URL = "https://api.marketcheck.com/v2/search/car/active"

@dataclass(frozen=True)
class MarketSearchResult:
    status: str
    message: str
    listings: list[dict[str, Any]]

def _number(value: Any, integer: bool = False) -> float | int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        cleaned = value.replace("$", "").replace(",", "").strip() if isinstance(value, str) else value
        number = float(cleaned)
        if number < 0 or number != number or number in (float("inf"), float("-inf")):
            return None
        return int(number) if integer else number
    except (TypeError, ValueError, OverflowError):
        return None

def _text(value: Any) -> str | None:
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return None
    text = str(value).strip()
    return text or None

def _safe_url(value: Any) -> str | None:
    text = _text(value)
    if not text:
        return None
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, ""))

def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}

def _image_urls(raw: dict[str, Any]) -> list[str]:
    media = _dict(raw.get("media"))
    candidates = []
    for value in (media.get("photo_links"), media.get("photos"), raw.get("photo_links"), raw.get("photos"), raw.get("image_url"), raw.get("thumbnail"), raw.get("primary_photo_url")):
        candidates.extend(value if isinstance(value, list) else [value])
    urls = []
    for candidate in candidates:
        if isinstance(candidate, dict): candidate = candidate.get("url") or candidate.get("href") or candidate.get("link")
        url = _safe_url(candidate)
        if url and url not in urls: urls.append(url)
        if len(urls) == 5: break
    return urls

def _normalize_listing(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    price = _number(raw.get("price"))
    if price is None or price <= 0:
        return None
    build = _dict(raw.get("build"))
    dealer = _dict(raw.get("dealer"))
    location = _dict(dealer.get("location"))
    heading = _text(raw.get("heading") or raw.get("title"))
    year = _number(build.get("year", raw.get("year")), integer=True)
    make = _text(build.get("make") or raw.get("make"))
    model = _text(build.get("model") or raw.get("model"))
    trim = _text(build.get("trim") or raw.get("trim"))
    if not heading:
        heading = " ".join(str(value) for value in (year, make, model, trim) if value) or None
    images = _image_urls(raw)
    return {
        "title": heading, "price": price,
        "mileage": _number(raw.get("miles", raw.get("mileage")), integer=True),
        "vin": _text(raw.get("vin")), "year": year, "make": make,
        "model": model, "trim": trim,
        "dealer": _text(dealer.get("name") or raw.get("seller_name") or raw.get("dealer_name")),
        "city": _text(dealer.get("city") or location.get("city") or raw.get("city")),
        "state": _text(dealer.get("state") or location.get("state") or raw.get("state")),
        "distance": _number(raw.get("dist", raw.get("distance"))),
        "link": _safe_url(raw.get("vdp_url") or raw.get("listing_url") or raw.get("url")),
        "source": "MarketCheck", "image_url": images[0] if images else None,
        "image_urls": images, "_raw": raw,
    }

def _dedupe_and_sort(raw_listings: list, limit: int) -> list[dict[str, Any]]:
    unique: dict[tuple, dict[str, Any]] = {}
    for raw in raw_listings:
        try:
            item = _normalize_listing(raw)
        except Exception:
            continue
        if not item:
            continue
        if item["vin"]:
            key = ("vin", item["vin"].upper())
        elif item["link"]:
            key = ("url", item["link"].lower())
        else:
            key = ("fallback", (item["title"] or "").casefold(),
                   (item["dealer"] or "").casefold(), item["price"])
        unique.setdefault(key, item)
    def sort_key(item: dict) -> tuple:
        mileage = item["mileage"] if item["mileage"] is not None else float("inf")
        return item["price"], mileage, (item["title"] or "").casefold()
    return sorted(unique.values(), key=sort_key)[:min(5, max(1, limit))]

def search_similar_vehicles(year: int, make: str, model: str, zip_code: str,
                            radius: int, limit: int = 5) -> MarketSearchResult:
    if not year or not str(make or "").strip() or not str(model or "").strip():
        return MarketSearchResult("invalid_vehicle", "Year, make, and model are required for a market search.", [])
    api_key = str(Config.MARKETCHECK_API_KEY or "").strip()
    if not api_key:
        return MarketSearchResult("not_configured", "Add a MarketCheck API key to search live inventory.", [])
    result_limit = min(5, max(1, int(limit)))
    params = {
        "api_key": api_key, "year": str(year), "make": str(make), "model": str(model),
        "zip": str(zip_code), "radius": int(radius), "start": 0,
        "rows": min(10, result_limit * 2), "has_price": "true",
        "sort_by": "price", "sort_order": "asc",
    }
    try:
        with requests.Session() as session:
            response = session.get(MARKETCHECK_ACTIVE_URL, params=params,
                                   headers={"Accept": "application/json"},
                                   timeout=Config.MARKETCHECK_TIMEOUT)
            response.raise_for_status()
            payload = response.json()
    except (requests.Timeout, requests.ConnectionError):
        return MarketSearchResult("service_error", "Market inventory is temporarily unavailable.", [])
    except (requests.RequestException, ValueError):
        return MarketSearchResult("service_error", "Market inventory is temporarily unavailable.", [])
    if not isinstance(payload, dict) or not isinstance(payload.get("listings"), list):
        return MarketSearchResult("service_error", "MarketCheck returned an unexpected response.", [])
    listings = _dedupe_and_sort(payload["listings"], result_limit)
    if not listings:
        return MarketSearchResult("no_results", "No matching vehicles for sale were found.", [])
    if len(listings) == 1:
        message = "One comparable vehicle was found."
    else:
        message = f"{len(listings)} comparable vehicles were found."
    return MarketSearchResult("success", message, listings)
