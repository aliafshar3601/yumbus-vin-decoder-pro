# YUMBUS AUTO PLATFORM

## Yumbus VIN Decoder Pro — Phase 1

A focused Flask application that validates 17-character VINs, decodes them through the official NHTSA vPIC API, and stores vehicle records in SQLite. Phase 1 deliberately contains no authentication, MarketCheck integration, or future platform modules.

## Installation

### Ubuntu setup

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip curl
```

Create the environment and install requirements:

```bash
cd /path/to/vin_decoder
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

For production, replace `SECRET_KEY` with a long random value. `DATABASE_PATH`, `FLASK_HOST`, `FLASK_PORT`, and `FLASK_DEBUG` default to `data/vin_decoder.db`, `0.0.0.0`, `5000`, and `False`.

## Run application

```bash
source .venv/bin/activate
python app.py
```

Open `http://localhost:5000`. The database and log are created automatically under `data/` and `logs/`.

## Run tests

Tests mock the NHTSA boundary and never make live API calls.

```bash
pytest -q
python -m py_compile app.py config.py database.py decoder.py models.py
```

## Health check and API examples

```bash
curl http://localhost:5000/health

curl -X POST http://localhost:5000/api/decode \
  -H 'Content-Type: application/json' \
  -d '{"vin":"1HGCM82633A004352"}'
```

The API normalizes and validates the VIN, calls vPIC, and upserts the record into `vehicle_vin_decodes`. Displayed style priority is Trim, Series, then Body Class.

## Project layout

`app.py` owns routes and startup; `decoder.py` owns validation and vPIC integration; `database.py` owns parameterized SQLite operations; `models.py` defines the vehicle data contract. Templates and static assets provide a framework-free responsive interface.
