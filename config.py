import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

def _as_bool(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "development-only-change-me")
    DATABASE_PATH = os.getenv("DATABASE_PATH", "data/vin_decoder.db")
    FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
    FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
    FLASK_DEBUG = _as_bool(os.getenv("FLASK_DEBUG", "False"))
    JSON_SORT_KEYS = False
    MARKETCHECK_API_KEY = os.getenv("MARKETCHECK_API_KEY", "").strip()
    DEFAULT_ZIP = os.getenv("DEFAULT_ZIP", "91362").strip()
    MARKETCHECK_RADIUS = int(os.getenv("MARKETCHECK_RADIUS", "200"))
    MARKETCHECK_TIMEOUT = float(os.getenv("MARKETCHECK_TIMEOUT", "20"))
    NHTSA_RECALL_TIMEOUT = float(os.getenv("NHTSA_RECALL_TIMEOUT", "10"))
    MARKETCHECK_MAX_RESULTS = min(5, max(1, int(os.getenv("MARKETCHECK_MAX_RESULTS", "5"))))
    APP_VERSION = os.getenv("APP_VERSION", "4.0.0-phase4")
    MARKET_PROVIDER = os.getenv("MARKET_PROVIDER", "marketcheck").strip().lower()
    VIN_CACHE_MAX_AGE_DAYS = int(os.getenv("VIN_CACHE_MAX_AGE_DAYS", "3650"))
    MARKET_CACHE_MAX_AGE_MINUTES = int(os.getenv("MARKET_CACHE_MAX_AGE_MINUTES", "240"))
    RECALL_CACHE_MAX_AGE_HOURS = int(os.getenv("RECALL_CACHE_MAX_AGE_HOURS", "24"))
    JOB_MAX_ATTEMPTS = max(1, int(os.getenv("JOB_MAX_ATTEMPTS", "3")))
    JOB_RETRY_DELAY_MINUTES = max(1, int(os.getenv("JOB_RETRY_DELAY_MINUTES", "15")))
    JOB_PROCESS_BATCH_SIZE = min(50, max(1, int(os.getenv("JOB_PROCESS_BATCH_SIZE", "10"))))
