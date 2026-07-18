# Yumbus VIN Decoder Pro

Yumbus VIN Decoder Pro is a standalone Flask application that validates VINs, decodes them with the official NHTSA vPIC service, stores decoded vehicles in SQLite, and optionally searches MarketCheck active dealer inventory for up to five comparable vehicles. Phase 2 preserves VIN decoding when market inventory is unavailable.

## Phase 2 features

- NHTSA remains the primary VIN-decoding service.
- Optional MarketCheck active-inventory search by decoded year, make, and model.
- Up to five valid listings, deduplicated and sorted by lowest selling price.
- Listing price, mileage, trim, VIN, dealer, location, distance, link, and source.
- Server-side API-key handling; keys and raw provider JSON are never returned to the browser.
- Live results replace saved comparables. Service failures can show previously saved listings as cached results.
- SQLite schema initialization upgrades existing databases without deleting VIN records.
- Optional `POST /api/vehicles/<id>/market/refresh` endpoint that searches again without decoding the VIN.

## Setup

MarketCheck access requires an account and an API key. Obtain one through the [official MarketCheck developer portal](https://www.marketcheck.com/automotive/api) and confirm that your plan permits the Cars active inventory endpoint. The app works without a key; only live inventory search is disabled.

```bash
cd ~/projects/vin_decoder
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
python3 app.py
```

For a new checkout without a virtual environment, first run `python3 -m venv .venv`. Never commit `.env` or paste a real key into source, tests, HTML, JavaScript, logs, or documentation.

Example `.env` (placeholder only):

```dotenv
MARKETCHECK_API_KEY=replace_with_your_real_key
DEFAULT_ZIP=91362
MARKETCHECK_RADIUS=200
MARKETCHECK_TIMEOUT=20
MARKETCHECK_MAX_RESULTS=5
```

Other supported settings are `SECRET_KEY`, `DATABASE_PATH`, `FLASK_HOST`, `FLASK_PORT`, and `FLASK_DEBUG`. Market settings default to ZIP `91362`, radius `200` miles, timeout `20` seconds, and at most `5` results. `MARKETCHECK_MAX_RESULTS` is capped at five.

## Running without MarketCheck

Leave `MARKETCHECK_API_KEY` blank. VIN validation, NHTSA decoding, and SQLite saving continue normally. The API returns `market.status: "not_configured"`; if the same decoded vehicle already has saved listings, it also returns those listings with `market.cached: true`.

Live results have `cached: false`. A successful live search replaces the vehicle's previously saved comparables. A timeout, rejected request, invalid response, or connection failure does not delete saved listings. A valid response with no usable results returns an empty list for that request.

## API examples

```bash
curl http://127.0.0.1:5000/health

curl -X POST http://127.0.0.1:5000/api/decode \
  -H 'Content-Type: application/json' \
  -d '{"vin":"1HGCM82633A004352"}'

curl -X POST http://127.0.0.1:5000/api/vehicles/1/market/refresh
```

Example response (illustrative data, not a live result):

```json
{
  "vehicle": {
    "id": 1,
    "vin": "1HGCM82633A004352",
    "year": "2003",
    "make": "HONDA",
    "model": "Accord",
    "style": "EX-V6",
    "body_class": "Coupe",
    "trim": "EX-V6",
    "series": ""
  },
  "market": {
    "status": "success",
    "message": "One comparable vehicle was found.",
    "cached": false,
    "search": {"year": "2003", "make": "HONDA", "model": "Accord", "zip": "91362", "radius": 200},
    "listings": [{
      "title": "2003 Honda Accord EX V6",
      "price": 5995.0,
      "mileage": 142000,
      "vin": "EXAMPLEVIN0000001",
      "year": 2003,
      "make": "Honda",
      "model": "Accord",
      "trim": "EX V6",
      "dealer": "Example Motors",
      "city": "Los Angeles",
      "state": "CA",
      "distance": 23.4,
      "link": "https://example.com/listing",
      "source": "MarketCheck"
    }]
  }
}
```

Successful VIN decoding returns HTTP 200 even when market search is unavailable. Invalid input returns 400, an NHTSA failure returns 502, and unexpected internal failures return a safe 500 response.

## Tests

Tests mock NHTSA and MarketCheck; pytest makes no live external API calls.

```bash
python -m pytest -q
python -m compileall .
```

## Troubleshooting

- No API key: VIN decoding still works. Add `MARKETCHECK_API_KEY` to `.env`, then restart Flask for live listings.
- HTTP 401 or 403: confirm the key is correct and authorized for the Cars active inventory API. Do not paste it into a URL, issue, or log.
- Quota exhausted: wait for the plan's quota reset or adjust the MarketCheck subscription; saved comparables remain available as cached results.
- Timeout: reduce `MARKETCHECK_RADIUS`, verify connectivity, or raise `MARKETCHECK_TIMEOUT` cautiously. VIN decoding still succeeds.
- No matching vehicles: confirm the decoded year, make, and model and consider a larger permitted radius. Older or uncommon vehicles may have no active listings.

## Project layout

`app.py` owns Flask routes and orchestration. `decoder.py` owns VIN validation and NHTSA vPIC integration. `marketcheck.py` owns all MarketCheck request and normalization behavior. `database.py` owns parameterized SQLite operations. `models.py` defines the decoded vehicle contract. The template and static assets provide the framework-free responsive interface.

## Phase 3 features

Phase 3 adds expanded normalized vPIC specifications, saved decode history at /history, vehicle detail pages at /vehicles/<id>, SQL search/filter/pagination, NHTSA safety recalls, safe MarketCheck image URLs, and JSON/CSV downloads.

Recall lookup uses NHTSA's official year/make/model endpoint for individual user-initiated requests. These are model-level results, not confirmation that a recall applies to the exact VIN. Verify applicability and safety decisions with the manufacturer or official NHTSA resources. The app never performs bulk recall crawling. Service errors preserve saved recalls; confirmed no-results responses clear stale recalls. Refresh with POST /api/vehicles/<id>/recalls/refresh without decoding again.

Specifications are grouped into Identity, Body, Powertrain, Electric, Manufacturing, and Other; empty groups are omitted. Startup migrations use schema_migrations and PRAGMA table_info, add absent columns only, preserve existing Phase 1/2 data, and are idempotent.

API additions include GET /api/vehicles, GET /api/vehicles/<id>, and JSON or CSV at /api/vehicles/<id>/export.json and export.csv. CSV rows use vehicle, specification, listing, and recall record types and neutralize formula-leading untrusted text. Raw provider JSON and API keys are excluded.

Images are never downloaded, proxied, or stored as binary data. Only the primary safe HTTP(S) URL is persisted; up to five normalized URLs may be returned from live MarketCheck data. Missing images use a neutral placeholder.

If recalls are unavailable, verify connectivity and NHTSA service status, then retry from the detail page. VIN decoding and market data remain available. Keep .env private; VIN history is sensitive and should be protected by host-level access controls because this standalone phase intentionally has no authentication.

## Phase 4 versioned vehicle intelligence API

Phase 4 exposes a reusable REST service under /api/v1 while preserving every Phase 1-3 browser and legacy API route. app.py remains the development entry point and application factory; api_v1.py contains versioned HTTP handling, services.py owns framework-independent orchestration and freshness rules, providers.py adapts MarketCheck behind a provider registry, jobs.py processes durable refresh work, database.py owns SQLite migrations/state, errors.py owns stable envelopes, and openapi.py builds the OpenAPI document.

Interactive documentation is available at /api/docs and OpenAPI 3.0 JSON at /api/v1/openapi.json. Every versioned response contains ok, request_id, data/meta or a structured error. A safe printable X-Request-ID up to 128 characters is preserved; otherwise a UUID is generated and returned in the X-Request-ID response header.

Cache defaults are 3650 days for VIN data, 240 minutes for market listings, and 24 hours for recalls. Freshness calculation is UTC-aware, tolerates legacy malformed timestamps, and never triggers provider calls. MARKET_PROVIDER supports marketcheck and none.

Refresh jobs are stored in SQLite migration version 2. The refresh_jobs table supports idempotent enqueueing, transactional claiming, attempt counts, lock tokens, retry timing, stale-lock recovery, safe result summaries, and market_refresh or recall_refresh types. POST /api/v1/jobs/process manually processes up to 50 queued jobs. This endpoint and the SQLite processor are temporary Phase 4 infrastructure: production deployment must add authentication and replace manual processing with a secured worker. SQLite is not a full distributed job queue.

Examples:

    curl http://127.0.0.1:5000/api/v1
    curl http://127.0.0.1:5000/api/v1/health
    curl http://127.0.0.1:5000/api/v1/readiness
    curl -X POST http://127.0.0.1:5000/api/v1/decode -H 'Content-Type: application/json' -d '{"vin":"1HGCM82633A004352","options":{"enqueue_refresh":true}}'
    curl http://127.0.0.1:5000/api/v1/vehicles
    curl http://127.0.0.1:5000/api/v1/vins/1HGCM82633A004352
    curl -X POST http://127.0.0.1:5000/api/v1/vehicles/1/refresh -H 'Content-Type: application/json' -d '{"market":true,"recalls":true,"mode":"enqueue"}'
    curl http://127.0.0.1:5000/api/v1/jobs/1
    curl -X POST http://127.0.0.1:5000/api/v1/jobs/process -H 'Content-Type: application/json' -d '{"limit":10}'
    curl -X POST http://127.0.0.1:5000/api/v1/integrations/ims-next/enrich -H 'Content-Type: application/json' -d '{"vin":"1HGCM82633A004352","stock_number":"A10234","asking_price":12995,"options":{"enqueue_refresh":true}}'

The IMS Next endpoint is an integration boundary only. It does not access IMS Next or persist customer data. Correlation metadata is echoed only in the response. Market comparisons are not appraisals or guaranteed values. MarketCheck availability depends on the configured plan, and NHTSA recall matches may be model-level rather than VIN-confirmed. Authentication is intentionally not included until a future phase.
