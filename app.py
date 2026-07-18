import logging
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from config import BASE_DIR, Config
from database import init_db, save_vehicle
from decoder import DecodeError, decode_vin, normalize_vin, validate_vin

SERVICE_NAME = "Yumbus VIN Decoder Pro"

def _database_path(app: Flask) -> str:
    path = Path(app.config["DATABASE_PATH"])
    return str(path if path.is_absolute() else BASE_DIR / path)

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
            save_vehicle(_database_path(app), vehicle)
        except DecodeError as exc:
            app.logger.warning("VIN decode failed for %s: %s", vin, exc)
            return jsonify(error=str(exc)), 502
        except Exception:
            app.logger.exception("Unexpected VIN decode error")
            return jsonify(error="An unexpected error occurred. Please try again."), 500
        return jsonify(vehicle=vehicle.to_dict())

    return app

app = create_app()

if __name__ == "__main__":
    app.run(host=app.config["FLASK_HOST"], port=app.config["FLASK_PORT"],
            debug=app.config["FLASK_DEBUG"])
