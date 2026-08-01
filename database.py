import json, sqlite3
from datetime import UTC,datetime
from pathlib import Path
from models import Vehicle

VEHICLE_FIELDS=("manufacturer","vehicle_type","doors","drive_type","fuel_type_primary","fuel_type_secondary","engine_cylinders","displacement_l","engine_hp","engine_model","transmission_style","transmission_speeds","electrification_level","battery_type","charger_level","gross_vehicle_weight_rating","wheel_base","cab_type","bed_type","bed_length_inches","plant_city","plant_state","plant_country","destination_market","nhtsa_error_code","nhtsa_error_text")
COLUMN_TYPES={"doors":"INTEGER","engine_cylinders":"INTEGER","transmission_speeds":"INTEGER","displacement_l":"REAL","engine_hp":"REAL","wheel_base":"REAL","bed_length_inches":"REAL"}
SCHEMA="""
CREATE TABLE IF NOT EXISTS vehicle_vin_decodes(id INTEGER PRIMARY KEY AUTOINCREMENT,vin TEXT NOT NULL UNIQUE,year TEXT,make TEXT,model TEXT,style TEXT,body_class TEXT,trim TEXT,series TEXT,raw_json TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vehicle_market_listings(id INTEGER PRIMARY KEY AUTOINCREMENT,decoded_vehicle_id INTEGER NOT NULL,listing_vin TEXT,title TEXT,year INTEGER,make TEXT,model TEXT,trim TEXT,price REAL,mileage INTEGER,dealer_name TEXT,city TEXT,state TEXT,distance REAL,listing_url TEXT,source TEXT NOT NULL,raw_json TEXT,fetched_at TEXT NOT NULL,FOREIGN KEY(decoded_vehicle_id) REFERENCES vehicle_vin_decodes(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_market_vehicle ON vehicle_market_listings(decoded_vehicle_id);
CREATE INDEX IF NOT EXISTS idx_market_vin ON vehicle_market_listings(listing_vin);
CREATE INDEX IF NOT EXISTS idx_market_price ON vehicle_market_listings(price);
CREATE INDEX IF NOT EXISTS idx_market_fetched ON vehicle_market_listings(fetched_at);
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY,name TEXT NOT NULL,applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vehicle_recalls(id INTEGER PRIMARY KEY AUTOINCREMENT,decoded_vehicle_id INTEGER NOT NULL,campaign_number TEXT,manufacturer TEXT,component TEXT,summary TEXT,consequence TEXT,remedy TEXT,notes TEXT,report_received_date TEXT,park_it INTEGER,park_outside INTEGER,lookup_type TEXT,source TEXT NOT NULL,raw_json TEXT,fetched_at TEXT NOT NULL,FOREIGN KEY(decoded_vehicle_id) REFERENCES vehicle_vin_decodes(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_recall_vehicle ON vehicle_recalls(decoded_vehicle_id);
CREATE INDEX IF NOT EXISTS idx_recall_campaign ON vehicle_recalls(campaign_number);
CREATE INDEX IF NOT EXISTS idx_recall_date ON vehicle_recalls(report_received_date);
CREATE INDEX IF NOT EXISTS idx_recall_fetched ON vehicle_recalls(fetched_at);
"""

def _connect(path):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);c=sqlite3.connect(p);c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON");return c

def init_db(path):
    with _connect(path) as c:
        c.executescript(SCHEMA)
        existing={r["name"] for r in c.execute("PRAGMA table_info(vehicle_vin_decodes)")}
        for name in VEHICLE_FIELDS:
            if name not in existing:c.execute(f"ALTER TABLE vehicle_vin_decodes ADD COLUMN {name} {COLUMN_TYPES.get(name,'TEXT')}")
        market={r["name"] for r in c.execute("PRAGMA table_info(vehicle_market_listings)")}
        if "image_url" not in market:c.execute("ALTER TABLE vehicle_market_listings ADD COLUMN image_url TEXT")
        c.execute("INSERT OR IGNORE INTO schema_migrations VALUES(1,?,?)",("Phase 3 vehicle specifications, recalls, and images",datetime.now(UTC).isoformat()))
        has_v3=c.execute("SELECT 1 FROM schema_migrations WHERE version=3").fetchone()
        if not has_v3:
            c.executescript((Path(__file__).resolve().parent/"migrations"/"003_quick_deals.sql").read_text())
            applied=datetime.now(UTC).isoformat()
            c.execute("INSERT INTO schema_migrations VALUES(3,?,?)",("Prospects and saved Quick Deals",applied))
            c.execute("INSERT INTO schema_migrations VALUES(4,?,?)",("Optional vehicle and customer Quick Deals",applied))
        elif not c.execute("SELECT 1 FROM schema_migrations WHERE version=4").fetchone():
            c.executescript((Path(__file__).resolve().parent/"migrations"/"004_optional_vehicle_customer.sql").read_text())
            c.execute("INSERT INTO schema_migrations VALUES(4,?,?)",("Optional vehicle and customer Quick Deals",datetime.now(UTC).isoformat()))
        if not c.execute("SELECT 1 FROM schema_migrations WHERE version=5").fetchone():
            c.executescript((Path(__file__).resolve().parent/"migrations"/"005_registration_fees.sql").read_text())
            c.execute("INSERT INTO schema_migrations VALUES(5,?,?)",("Quick Deal registration fees",datetime.now(UTC).isoformat()))
    init_jobs(path)

def save_vehicle(path,vehicle:Vehicle):
    timestamp=datetime.now(UTC).isoformat(); data=vehicle.to_dict()
    base=("vin","year","make","model","style","body_class","trim","series"); columns=base+VEHICLE_FIELDS
    values=[data.get(k) for k in columns]+[json.dumps(vehicle.raw_json),timestamp,timestamp]
    updates=",".join(f"{k}=excluded.{k}" for k in columns if k!="vin")
    sql=f"INSERT INTO vehicle_vin_decodes ({','.join(columns)},raw_json,created_at,updated_at) VALUES ({','.join('?' for _ in values)}) ON CONFLICT(vin) DO UPDATE SET {updates},raw_json=excluded.raw_json,updated_at=excluded.updated_at"
    with _connect(path) as c:
        c.execute(sql,values);return int(c.execute("SELECT id FROM vehicle_vin_decodes WHERE vin=?",(vehicle.vin,)).fetchone()["id"])

def _public_vehicle(row):
    if not row:return None
    data=dict(row);data.pop("raw_json",None);return data

def get_vehicle(path,vin):
    with _connect(path) as c:row=c.execute("SELECT * FROM vehicle_vin_decodes WHERE vin=?",(vin,)).fetchone()
    return dict(row) if row else None

def get_vehicle_by_id(path,vehicle_id):
    with _connect(path) as c:row=c.execute("SELECT * FROM vehicle_vin_decodes WHERE id=?",(vehicle_id,)).fetchone()
    return _public_vehicle(row)

def replace_market_listings(path,vehicle_id,listings):
    now=datetime.now(UTC).isoformat()
    sql="INSERT INTO vehicle_market_listings(decoded_vehicle_id,listing_vin,title,year,make,model,trim,price,mileage,dealer_name,city,state,distance,listing_url,source,raw_json,fetched_at,image_url) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    with _connect(path) as c:
        c.execute("DELETE FROM vehicle_market_listings WHERE decoded_vehicle_id=?",(vehicle_id,))
        for x in listings:
            public={k:v for k,v in x.items() if not k.startswith("_")}
            c.execute(sql,(vehicle_id,x.get("vin"),x.get("title"),x.get("year"),x.get("make"),x.get("model"),x.get("trim"),x.get("price"),x.get("mileage"),x.get("dealer"),x.get("city"),x.get("state"),x.get("distance"),x.get("link"),x.get("source") or "MarketCheck",json.dumps(x.get("_raw",public),default=str),now,x.get("image_url")))

def get_market_listings(path,vehicle_id,limit=5):
    with _connect(path) as c:rows=c.execute("SELECT title,price,mileage,listing_vin vin,year,make,model,trim,dealer_name dealer,city,state,distance,listing_url link,source,image_url,fetched_at FROM vehicle_market_listings WHERE decoded_vehicle_id=? ORDER BY price,mileage,title COLLATE NOCASE LIMIT ?",(vehicle_id,min(100,max(0,int(limit))))).fetchall()
    return [dict(r) for r in rows]

def replace_vehicle_recalls(path,vehicle_id,recalls,lookup_type):
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        c.execute("DELETE FROM vehicle_recalls WHERE decoded_vehicle_id=?",(vehicle_id,))
        for x in recalls:c.execute("INSERT INTO vehicle_recalls(decoded_vehicle_id,campaign_number,manufacturer,component,summary,consequence,remedy,notes,report_received_date,park_it,park_outside,lookup_type,source,raw_json,fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(vehicle_id,x.get("campaign_number"),x.get("manufacturer"),x.get("component"),x.get("summary"),x.get("consequence"),x.get("remedy"),x.get("notes"),x.get("report_received_date"),x.get("park_it"),x.get("park_outside"),lookup_type,x.get("source") or "NHTSA",json.dumps(x),now))

def get_vehicle_recalls(path,vehicle_id):
    with _connect(path) as c:rows=c.execute("SELECT campaign_number,manufacturer,component,summary,consequence,remedy,notes,report_received_date,park_it,park_outside,lookup_type,source,fetched_at FROM vehicle_recalls WHERE decoded_vehicle_id=? ORDER BY report_received_date DESC",(vehicle_id,)).fetchall()
    result=[]
    for r in rows:
        x=dict(r);x["park_it"]=None if x["park_it"] is None else bool(x["park_it"]);x["park_outside"]=None if x["park_outside"] is None else bool(x["park_outside"]);result.append(x)
    return result

SORTS={"newest":"v.updated_at DESC","oldest":"v.created_at ASC","make":"v.make COLLATE NOCASE, v.model COLLATE NOCASE","year_desc":"CAST(v.year AS INTEGER) DESC","year_asc":"CAST(v.year AS INTEGER) ASC"}
def list_vehicles(path,q="",make="",year="",sort="newest",page=1,per_page=25,vin="",model=""):
    try:page=max(1,int(page))
    except (TypeError,ValueError):page=1
    try:per_page=min(100,max(1,int(per_page)))
    except (TypeError,ValueError):per_page=25
    where=[];params=[]
    if q:
        where.append("(v.vin LIKE ? OR v.make LIKE ? OR v.model LIKE ? OR v.trim LIKE ? OR v.series LIKE ?)");params.extend([f"%{q}%"]*5)
    if make:where.append("v.make=? COLLATE NOCASE");params.append(make)
    if vin:where.append("v.vin=?");params.append(vin)
    if model:where.append("v.model=? COLLATE NOCASE");params.append(model)
    if year:where.append("v.year=?");params.append(str(year))
    clause=" WHERE "+" AND ".join(where) if where else ""
    with _connect(path) as c:
        total=c.execute("SELECT COUNT(*) FROM vehicle_vin_decodes v"+clause,params).fetchone()[0]
        rows=c.execute(f"""SELECT v.id,v.vin,v.year,v.make,v.model,v.trim,v.style,v.series,v.created_at,v.updated_at,
        (SELECT COUNT(*) FROM vehicle_market_listings m WHERE m.decoded_vehicle_id=v.id) listing_count,
        (SELECT COUNT(*) FROM vehicle_recalls r WHERE r.decoded_vehicle_id=v.id) recall_count
        FROM vehicle_vin_decodes v{clause} ORDER BY {SORTS.get(sort,SORTS['newest'])} LIMIT ? OFFSET ?""",params+[per_page,(page-1)*per_page]).fetchall()
    return [dict(r) for r in rows],{"page":page,"per_page":per_page,"total_items":total,"total_pages":(total+per_page-1)//per_page}

def vehicle_filters(path):
    with _connect(path) as c:
        makes=[r[0] for r in c.execute("SELECT DISTINCT make FROM vehicle_vin_decodes WHERE make IS NOT NULL AND make<>'' ORDER BY make COLLATE NOCASE")]
        years=[r[0] for r in c.execute("SELECT DISTINCT year FROM vehicle_vin_decodes WHERE year IS NOT NULL AND year<>'' ORDER BY CAST(year AS INTEGER) DESC")]
    return makes,years

JOB_SCHEMA = """
CREATE TABLE IF NOT EXISTS refresh_jobs(
 id INTEGER PRIMARY KEY AUTOINCREMENT, job_type TEXT NOT NULL,
 decoded_vehicle_id INTEGER NOT NULL, status TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 3,
 payload_json TEXT, result_json TEXT, error_code TEXT, error_message TEXT,
 created_at TEXT NOT NULL, started_at TEXT, completed_at TEXT, next_attempt_at TEXT,
 locked_at TEXT, lock_token TEXT,
 FOREIGN KEY(decoded_vehicle_id) REFERENCES vehicle_vin_decodes(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON refresh_jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_type ON refresh_jobs(job_type);
CREATE INDEX IF NOT EXISTS idx_jobs_vehicle ON refresh_jobs(decoded_vehicle_id);
CREATE INDEX IF NOT EXISTS idx_jobs_next_attempt ON refresh_jobs(next_attempt_at);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON refresh_jobs(created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_active_unique
 ON refresh_jobs(decoded_vehicle_id,job_type) WHERE status IN ('queued','running');
"""

def init_jobs(path):
    with _connect(path) as c:
        c.executescript(JOB_SCHEMA)
        c.execute("INSERT OR IGNORE INTO schema_migrations VALUES(2,?,?)",
                  ("Phase 4 durable refresh jobs",datetime.now(UTC).isoformat()))

def database_ready(path):
    required={"vehicle_vin_decodes","vehicle_market_listings","vehicle_recalls","schema_migrations","refresh_jobs"}
    try:
        with _connect(path) as c:
            found={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            c.execute("SELECT 1").fetchone()
        return required<=found
    except sqlite3.Error:return False

def get_vehicle_by_vin_public(path,vin):
    with _connect(path) as c:row=c.execute("SELECT * FROM vehicle_vin_decodes WHERE vin=?",(vin,)).fetchone()
    return _public_vehicle(row)

def latest_cache_timestamps(path,vehicle_id):
    with _connect(path) as c:
        market=c.execute("SELECT MAX(fetched_at) FROM vehicle_market_listings WHERE decoded_vehicle_id=?",(vehicle_id,)).fetchone()[0]
        recalls=c.execute("SELECT MAX(fetched_at) FROM vehicle_recalls WHERE decoded_vehicle_id=?",(vehicle_id,)).fetchone()[0]
    return {"market":market,"recalls":recalls}

def enqueue_refresh_job(path,vehicle_id,job_type,max_attempts=3,payload=None):
    if job_type not in {"market_refresh","recall_refresh"}:raise ValueError("Unsupported job type")
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        row=c.execute("SELECT * FROM refresh_jobs WHERE decoded_vehicle_id=? AND job_type=? AND status IN ('queued','running')",(vehicle_id,job_type)).fetchone()
        if row:return dict(row),False
        c.execute("INSERT INTO refresh_jobs(job_type,decoded_vehicle_id,status,max_attempts,payload_json,created_at,next_attempt_at) VALUES(?,?,'queued',?,?,?,?)",(job_type,vehicle_id,max_attempts,json.dumps(payload or {}),now,now))
        row=c.execute("SELECT * FROM refresh_jobs WHERE id=last_insert_rowid()").fetchone()
    return dict(row),True

def _safe_job(row):
    if not row:return None
    x=dict(row);x.pop("payload_json",None)
    try:x["result_summary"]=json.loads(x.pop("result_json") or "null")
    except (ValueError,TypeError):x["result_summary"]=None
    x.pop("lock_token",None);return x

def get_refresh_job(path,job_id):
    with _connect(path) as c:row=c.execute("SELECT * FROM refresh_jobs WHERE id=?",(job_id,)).fetchone()
    return _safe_job(row)

def list_vehicle_jobs(path,vehicle_id):
    with _connect(path) as c:rows=c.execute("SELECT * FROM refresh_jobs WHERE decoded_vehicle_id=? ORDER BY created_at DESC",(vehicle_id,)).fetchall()
    return [_safe_job(r) for r in rows]

def recover_stale_jobs(path,stale_minutes=30):
    cutoff=(datetime.now(UTC)-__import__("datetime").timedelta(minutes=stale_minutes)).isoformat()
    with _connect(path) as c:
        result=c.execute("UPDATE refresh_jobs SET status='queued',locked_at=NULL,lock_token=NULL,started_at=NULL WHERE status='running' AND locked_at<?",(cutoff,))
        return result.rowcount

def claim_refresh_jobs(path,limit=10):
    import uuid
    now=datetime.now(UTC).isoformat();limit=min(50,max(1,int(limit)));claimed=[]
    with _connect(path) as c:
        c.execute("BEGIN IMMEDIATE")
        ids=[r[0] for r in c.execute("SELECT id FROM refresh_jobs WHERE status='queued' AND (next_attempt_at IS NULL OR next_attempt_at<=?) ORDER BY created_at LIMIT ?",(now,limit))]
        for job_id in ids:
            token=str(uuid.uuid4())
            c.execute("UPDATE refresh_jobs SET status='running',attempts=attempts+1,started_at=?,locked_at=?,lock_token=? WHERE id=? AND status='queued'",(now,now,token,job_id))
            row=c.execute("SELECT * FROM refresh_jobs WHERE id=?",(job_id,)).fetchone()
            if row:claimed.append(dict(row))
    return claimed

def complete_refresh_job(path,job_id,lock_token,result):
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        return c.execute("UPDATE refresh_jobs SET status='succeeded',result_json=?,completed_at=?,locked_at=NULL,lock_token=NULL,error_code=NULL,error_message=NULL WHERE id=? AND status='running' AND lock_token=?",(json.dumps(result),now,job_id,lock_token)).rowcount==1

def fail_refresh_job(path,job_id,lock_token,code,message,retry_delay_minutes=15,retryable=True):
    from datetime import timedelta
    safe=str(message or "Refresh failed.")[:300];now=datetime.now(UTC)
    with _connect(path) as c:
        row=c.execute("SELECT attempts,max_attempts FROM refresh_jobs WHERE id=? AND lock_token=?",(job_id,lock_token)).fetchone()
        if not row:return False
        retry=retryable and row["attempts"]<row["max_attempts"]
        c.execute("UPDATE refresh_jobs SET status=?,error_code=?,error_message=?,completed_at=?,next_attempt_at=?,locked_at=NULL,lock_token=NULL WHERE id=?",
          ("queued" if retry else "failed",code,safe,None if retry else now.isoformat(),(now+timedelta(minutes=retry_delay_minutes)).isoformat() if retry else None,job_id))
    return True
