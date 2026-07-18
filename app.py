import logging
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from config import BASE_DIR, Config
from database import (get_market_listings, get_vehicle_by_id, init_db,
                      replace_market_listings, save_vehicle)
from decoder import DecodeError, decode_vin, normalize_vin, validate_vin
from marketcheck import search_similar_vehicles

SERVICE_NAME = "Yumbus VIN Decoder Pro"

def _database_path(app: Flask) -> str:
    path = Path(app.config["DATABASE_PATH"])
    return str(path if path.is_absolute() else BASE_DIR / path)

def _public_listing(listing: dict) -> dict:
    return {key: value for key, value in listing.items() if not key.startswith("_")}

def _market_response(app: Flask, vehicle_id: int, vehicle: dict) -> dict:
    search = {
        "year": vehicle.get("year"), "make": vehicle.get("make"),
        "model": vehicle.get("model"), "zip": app.config["DEFAULT_ZIP"],
        "radius": app.config["MARKETCHECK_RADIUS"],
    }
    try:
        year = int(vehicle.get("year"))
    except (TypeError, ValueError):
        year = 0
    result = search_similar_vehicles(
        year, vehicle.get("make"), vehicle.get("model"),
        app.config["DEFAULT_ZIP"], app.config["MARKETCHECK_RADIUS"],
        app.config["MARKETCHECK_MAX_RESULTS"],
    )
    cached = False
    listings = result.listings
    if result.status == "success":
        replace_market_listings(_database_path(app), vehicle_id, listings)
    elif result.status in {"not_configured", "service_error"}:
        listings = get_market_listings(
            _database_path(app), vehicle_id, app.config["MARKETCHECK_MAX_RESULTS"]
        )
        cached = bool(listings)
    return {
        "status": result.status, "message": result.message, "cached": cached,
        "search": search, "listings": [_public_listing(item) for item in listings],
    }

def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    (BASE_DIR / "logs").mkdir(exist_ok=True)
    if not app.testing:
        logging.basicConfig(
            filename=BASE_DIR / "logs" / "vin_decoder.log",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
        )
    init_db(_database_path(app))

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return jsonify(ok=True, service=SERVICE_NAME)

    @app.post("/api/decode")
    def api_decode():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or "vin" not in payload:
            return jsonify(error="A VIN is required."), 400
        vin = normalize_vin(payload["vin"])
        valid, error = validate_vin(vin)
        if not valid:
            return jsonify(error=error), 400
        try:
            vehicle = decode_vin(vin)
            vehicle_id = save_vehicle(_database_path(app), vehicle)
        except DecodeError as exc:
            app.logger.warning("VIN decode failed for %s: %s", vin, exc)
            return jsonify(error=str(exc)), 502
        except Exception:
            app.logger.exception("Unexpected VIN decode error")
            return jsonify(error="An unexpected error occurred. Please try again."), 500
        vehicle_data = {"id": vehicle_id, **vehicle.to_dict()}
        try:
            market = _market_response(app, vehicle_id, vehicle_data)
        except Exception:
            app.logger.exception("Unexpected market search error")
            return jsonify(error="An unexpected error occurred. Please try again."), 500
        return jsonify(vehicle=vehicle_data, market=market)

    @app.post("/api/vehicles/<int:vehicle_id>/market/refresh")
    def market_refresh(vehicle_id: int):
        vehicle = get_vehicle_by_id(_database_path(app), vehicle_id)
        if not vehicle:
            return jsonify(error="Vehicle not found."), 404
        try:
            market = _market_response(app, vehicle_id, vehicle)
        except Exception:
            app.logger.exception("Unexpected market refresh error")
            return jsonify(error="An unexpected error occurred. Please try again."), 500
        return jsonify(market=market)

    return app

app = create_app()

if __name__ == "__main__":
    app.run(host=app.config["FLASK_HOST"], port=app.config["FLASK_PORT"],
            debug=app.config["FLASK_DEBUG"])
