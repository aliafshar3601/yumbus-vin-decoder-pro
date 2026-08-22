import json, sqlite3, uuid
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
        # Phase 5: Users and authentication
        if not c.execute("SELECT 1 FROM schema_migrations WHERE version=6").fetchone():
            c.executescript((Path(__file__).resolve().parent/"migrations"/"006_users_auth.sql").read_text())
            c.execute("INSERT INTO schema_migrations VALUES(6,?,?)",("User authentication and account management",datetime.now(UTC).isoformat()))
        if not c.execute("SELECT 1 FROM schema_migrations WHERE version=7").fetchone():
            c.executescript((Path(__file__).resolve().parent/"migrations"/"007_dealerships.sql").read_text())
            c.execute("INSERT INTO schema_migrations VALUES(7,?,?)",("Dealership company layer and full F&I fields",datetime.now(UTC).isoformat()))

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

# ==================== USER MANAGEMENT ====================

def create_user(path,email,password_hash,verification_token,token_expires):
    """Create a new user account."""
    now=datetime.now(UTC).isoformat()
    try:
        with _connect(path) as c:
            c.execute("INSERT INTO users(email,password_hash,is_verified,verification_token,verification_token_expires_at,created_at,updated_at) VALUES(?,?,0,?,?,?,?)",
                     (email.lower(),password_hash,verification_token,token_expires,now,now))
            user_id=c.execute("SELECT last_insert_rowid()").fetchone()[0]
        return {"id":user_id,"email":email.lower(),"is_verified":False}
    except sqlite3.IntegrityError:
        return None

def get_user_by_email(path,email):
    """Get user by email address."""
    with _connect(path) as c:
        row=c.execute("SELECT id,email,password_hash,is_verified,created_at FROM users WHERE email=?",(email.lower(),)).fetchone()
    return dict(row) if row else None

def get_user_by_id(path,user_id):
    """Get user by ID."""
    with _connect(path) as c:
        row=c.execute("SELECT id,email,is_verified,created_at FROM users WHERE id=?",(user_id,)).fetchone()
    return dict(row) if row else None

def verify_user_by_token(path,token):
    """Verify a user's email using verification token."""
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        row=c.execute("SELECT id,verification_token_expires_at FROM users WHERE verification_token=?",(token,)).fetchone()
        if not row:
            return None
        if row["verification_token_expires_at"] and row["verification_token_expires_at"]<now:
            return None
        c.execute("UPDATE users SET is_verified=1,verification_token=NULL,verification_token_expires_at=NULL,updated_at=? WHERE id=?",(now,row["id"]))
    return row["id"]

def user_exists(path,email):
    """Check if user with email exists."""
    with _connect(path) as c:
        return c.execute("SELECT 1 FROM users WHERE email=?",(email.lower(),)).fetchone() is not None

def save_vehicle_with_user(path,vehicle,user_id):
    """Save a vehicle and associate it with a user."""
    timestamp=datetime.now(UTC).isoformat()
    data=vehicle.to_dict()
    base=("vin","year","make","model","style","body_class","trim","series")
    columns=base+VEHICLE_FIELDS
    values=[data.get(k) for k in columns]+[json.dumps(vehicle.raw_json),user_id,timestamp,timestamp]
    updates=",".join(f"{k}=excluded.{k}" for k in columns if k!="vin")
    sql=f"INSERT INTO vehicle_vin_decodes ({','.join(columns)},raw_json,user_id,created_at,updated_at) VALUES ({','.join('?' for _ in values)}) ON CONFLICT(vin) DO UPDATE SET {updates},raw_json=excluded.raw_json,updated_at=excluded.updated_at"
    with _connect(path) as c:
        c.execute(sql,values)
        return int(c.execute("SELECT id FROM vehicle_vin_decodes WHERE vin=?",(vehicle.vin,)).fetchone()["id"])

# ==================== DEALERSHIP MANAGEMENT ====================

def create_dealership(path,name,address,city,state,zip_code,phone,license_number,dms_id,admin_user_id):
    """Create a new dealership and assign the creating user as admin."""
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        c.execute("INSERT INTO dealerships(name,address,city,state,zip_code,phone,license_number,dms_id,is_active,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,1,?,?)",
                 (name,address,city,state,zip_code,phone,license_number,dms_id,now,now))
        dealership_id=c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("UPDATE users SET dealership_id=?,role='admin',updated_at=? WHERE id=?",(dealership_id,now,admin_user_id))
    return dealership_id

def get_dealership(path,dealership_id):
    """Get dealership by ID."""
    with _connect(path) as c:
        row=c.execute("SELECT * FROM dealerships WHERE id=?",(dealership_id,)).fetchone()
    return dict(row) if row else None

def get_dealership_by_user(path,user_id):
    """Get the dealership a user belongs to."""
    with _connect(path) as c:
        row=c.execute("""SELECT d.* FROM dealerships d
            JOIN users u ON u.dealership_id=d.id
            WHERE u.id=?""",(user_id,)).fetchone()
    return dict(row) if row else None

def update_dealership(path,dealership_id,**fields):
    """Update dealership fields."""
    allowed={"name","address","city","state","zip_code","phone","license_number","dms_id","is_active"}
    updates={k:v for k,v in fields.items() if k in allowed}
    if not updates:return False
    now=datetime.now(UTC).isoformat()
    updates["updated_at"]=now
    set_clause=",".join(f"{k}=?" for k in updates)
    with _connect(path) as c:
        c.execute(f"UPDATE dealerships SET {set_clause} WHERE id=?",list(updates.values())+[dealership_id])
    return True

def list_dealerships(path):
    """List all active dealerships (super-admin use)."""
    with _connect(path) as c:
        rows=c.execute("SELECT * FROM dealerships ORDER BY name").fetchall()
    return [dict(r) for r in rows]

def assign_user_to_dealership(path,user_id,dealership_id,role="user"):
    """Assign a user to a dealership with a role."""
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        c.execute("UPDATE users SET dealership_id=?,role=?,updated_at=? WHERE id=?",(dealership_id,role,now,user_id))
    return True

def remove_user_from_dealership(path,user_id):
    """Remove a user from their dealership."""
    now=datetime.now(UTC).isoformat()
    with _connect(path) as c:
        c.execute("UPDATE users SET dealership_id=NULL,role='user',updated_at=? WHERE id=?",(now,user_id))
    return True

def get_dealership_users(path,dealership_id):
    """Get all users belonging to a dealership."""
    with _connect(path) as c:
        rows=c.execute("SELECT id,email,role,is_verified,created_at FROM users WHERE dealership_id=? ORDER BY role DESC,email",(dealership_id,)).fetchall()
    return [dict(r) for r in rows]

def get_unassigned_users(path):
    """Get users not yet assigned to any dealership."""
    with _connect(path) as c:
        rows=c.execute("SELECT id,email,is_verified,created_at FROM users WHERE dealership_id IS NULL AND is_verified=1 ORDER BY email").fetchall()
    return [dict(r) for r in rows]

# ==================== DEALERSHIP VEHICLES ====================

def save_vehicle_with_dealership(path,vehicle,dealership_id,user_id):
    """Save a vehicle and associate it with a dealership."""
    timestamp=datetime.now(UTC).isoformat()
    data=vehicle.to_dict()
    base=("vin","year","make","model","style","body_class","trim","series")
    columns=base+VEHICLE_FIELDS
    values=[data.get(k) for k in columns]+[json.dumps(vehicle.raw_json),dealership_id,user_id,timestamp,timestamp]
    updates=",".join(f"{k}=excluded.{k}" for k in columns if k!="vin")
    sql=f"INSERT INTO vehicle_vin_decodes ({','.join(columns)},raw_json,dealership_id,user_id,created_at,updated_at) VALUES ({','.join('?' for _ in values)}) ON CONFLICT(vin) DO UPDATE SET {updates},raw_json=excluded.raw_json,dealership_id=excluded.dealership_id,updated_at=excluded.updated_at"
    with _connect(path) as c:
        c.execute(sql,values)
        return int(c.execute("SELECT id FROM vehicle_vin_decodes WHERE vin=?",(vehicle.vin,)).fetchone()["id"])

def get_dealership_vehicles(path,dealership_id,q="",make="",year="",sort="newest",page=1,per_page=25):
    """List vehicles for a specific dealership."""
    try:page=max(1,int(page))
    except (TypeError,ValueError):page=1
    try:per_page=min(100,max(1,int(per_page)))
    except (TypeError,ValueError):per_page=25
    where=["v.dealership_id=?"];params=[dealership_id]
    if q:
        where.append("(v.vin LIKE ? OR v.make LIKE ? OR v.model LIKE ? OR v.trim LIKE ? OR v.series LIKE ?)");params.extend([f"%{q}%"]*5)
    if make:where.append("v.make=? COLLATE NOCASE");params.append(make)
    if year:where.append("v.year=?");params.append(year)
    where_clause=" AND ".join(where)
    order=SORTS.get(sort,"v.updated_at DESC")
    offset=(page-1)*per_page
    with _connect(path) as c:
        total=c.execute(f"SELECT COUNT(*) FROM vehicle_vin_decodes v WHERE {where_clause}",params).fetchone()[0]
        rows=c.execute(f"SELECT v.id,v.vin,v.year,v.make,v.model,v.trim,v.user_id,v.created_at,v.updated_at FROM vehicle_vin_decodes v WHERE {where_clause} ORDER BY {order} LIMIT ? OFFSET ?",params+[per_page,offset]).fetchall()
    items=[dict(r) for r in rows]
    pages=(total+per_page-1)//per_page if per_page else 1
    return items,{"page":page,"per_page":per_page,"total":total,"pages":pages}

# ==================== QUICK DEALS (DEALERSHIP-SCOPED) ====================

def save_quick_deal(path,dealership_id,user_id,deal_data):
    """Save a full F&I quick deal record linked to a dealership."""
    now=datetime.now(UTC).isoformat()
    d=deal_data
    with _connect(path) as c:
        # Upsert prospect if provided
        prospect_id=None
        if d.get("customer_email") or d.get("customer_first_name"):
            c.execute("""INSERT INTO prospects(first_name,last_name,phone,email,dealership_id,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(email) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name,
                phone=excluded.phone,updated_at=excluded.updated_at WHERE email!=''""",
                (d.get("customer_first_name",""),d.get("customer_last_name",""),
                 d.get("customer_phone",""),d.get("customer_email",""),dealership_id,now,now))
            if d.get("customer_email"):
                row=c.execute("SELECT id FROM prospects WHERE email=?",(d["customer_email"],)).fetchone()
                if row:prospect_id=row["id"]

        key=d.get("idempotency_key") or str(uuid.uuid4())
        c.execute("""INSERT INTO quick_deals(
            prospect_id,vehicle_id,idempotency_key,
            vin_snapshot,year_snapshot,make_snapshot,model_snapshot,trim_snapshot,decoded_success,
            deal_type,lender_name,
            cash_price_cents,cash_down_payment_cents,trade_in_credit_cents,payoff_balance_cents,
            accessories_cents,dmv_fees_cents,dealer_fee_cents,registration_fees_cents,
            sales_tax_rate,include_sales_tax,sales_tax_amount_cents,
            amount_financed_cents,apr,loan_term_months,
            estimated_monthly_payment_cents,total_of_payments_cents,total_interest_paid_cents,
            front_end_gross_cents,back_end_gross_cents,
            gap_insurance_cents,extended_warranty_cents,
            dealership_id,created_by_user_id,created_at,updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(idempotency_key) DO UPDATE SET
            lender_name=excluded.lender_name,deal_type=excluded.deal_type,
            cash_price_cents=excluded.cash_price_cents,cash_down_payment_cents=excluded.cash_down_payment_cents,
            trade_in_credit_cents=excluded.trade_in_credit_cents,
            amount_financed_cents=excluded.amount_financed_cents,apr=excluded.apr,
            loan_term_months=excluded.loan_term_months,
            estimated_monthly_payment_cents=excluded.estimated_monthly_payment_cents,
            front_end_gross_cents=excluded.front_end_gross_cents,
            back_end_gross_cents=excluded.back_end_gross_cents,
            gap_insurance_cents=excluded.gap_insurance_cents,
            extended_warranty_cents=excluded.extended_warranty_cents,
            updated_at=excluded.updated_at""",
            (prospect_id,d.get("vehicle_id"),key,
             d.get("vin"),d.get("year"),d.get("make"),d.get("model"),d.get("trim"),
             1 if d.get("vin") else 0,
             d.get("deal_type","finance"),d.get("lender_name"),
             _cents(d.get("cash_price")),_cents(d.get("down_payment")),
             _cents(d.get("trade_in_value")),_cents(d.get("payoff_balance")),
             _cents(d.get("accessories")),_cents(d.get("dmv_fees")),
             _cents(d.get("dealer_fee")),_cents(d.get("registration_fees")),
             d.get("tax_rate",0),1 if d.get("include_tax") else 0,
             _cents(d.get("tax_amount")),
             _cents(d.get("finance_amount")),d.get("apr",0),d.get("term_months",0),
             _cents(d.get("monthly_payment")),_cents(d.get("total_of_payments")),
             _cents(d.get("total_interest")),
             _cents(d.get("front_end_gross")),_cents(d.get("back_end_gross")),
             _cents(d.get("gap_insurance")),_cents(d.get("extended_warranty")),
             dealership_id,user_id,now,now))
        return c.execute("SELECT id FROM quick_deals WHERE idempotency_key=?",(key,)).fetchone()["id"]

def _cents(val):
    """Convert dollar amount to cents integer."""
    try:return int(round(float(val or 0)*100))
    except (TypeError,ValueError):return 0

def get_dealership_deals(path,dealership_id,q="",page=1,per_page=25):
    """List quick deals for a dealership."""
    try:page=max(1,int(page))
    except (TypeError,ValueError):page=1
    try:per_page=min(100,max(1,int(per_page)))
    except (TypeError,ValueError):per_page=25
    where=["qd.dealership_id=?"];params=[dealership_id]
    if q:
        where.append("(qd.vin_snapshot LIKE ? OR p.first_name LIKE ? OR p.last_name LIKE ? OR p.email LIKE ? OR qd.lender_name LIKE ?)")
        params.extend([f"%{q}%"]*5)
    where_clause=" AND ".join(where)
    offset=(page-1)*per_page
    with _connect(path) as c:
        total=c.execute(f"SELECT COUNT(*) FROM quick_deals qd LEFT JOIN prospects p ON p.id=qd.prospect_id WHERE {where_clause}",params).fetchone()[0]
        rows=c.execute(f"""SELECT qd.id,qd.vin_snapshot,qd.year_snapshot,qd.make_snapshot,qd.model_snapshot,
            qd.deal_type,qd.lender_name,qd.cash_price_cents,qd.amount_financed_cents,
            qd.estimated_monthly_payment_cents,qd.front_end_gross_cents,qd.back_end_gross_cents,
            qd.created_at,qd.updated_at,
            p.first_name,p.last_name,p.email,p.phone
            FROM quick_deals qd LEFT JOIN prospects p ON p.id=qd.prospect_id
            WHERE {where_clause} ORDER BY qd.created_at DESC LIMIT ? OFFSET ?""",
            params+[per_page,offset]).fetchall()
    items=[dict(r) for r in rows]
    pages=(total+per_page-1)//per_page if per_page else 1
    return items,{"page":page,"per_page":per_page,"total":total,"pages":pages}

def get_deal_by_id(path,deal_id,dealership_id):
    """Get a single deal, scoped to the dealership."""
    with _connect(path) as c:
        row=c.execute("""SELECT qd.*,p.first_name,p.last_name,p.email,p.phone,p.mobile
            FROM quick_deals qd LEFT JOIN prospects p ON p.id=qd.prospect_id
            WHERE qd.id=? AND qd.dealership_id=?""",(deal_id,dealership_id)).fetchone()
    return dict(row) if row else None

def get_user_vehicles(path,user_id,q="",make="",year="",sort="newest",page=1,per_page=25):
    """List vehicles for a specific user."""
    try:page=max(1,int(page))
    except (TypeError,ValueError):page=1
    try:per_page=min(100,max(1,int(per_page)))
    except (TypeError,ValueError):per_page=25
    where=["v.user_id=?"];params=[user_id]
    if q:
        where.append("(v.vin LIKE ? OR v.make LIKE ? OR v.model LIKE ? OR v.trim LIKE ? OR v.series LIKE ?)");params.extend([f"%{q}%"]*5)
    if make:where.append("v.make=? COLLATE NOCASE");params.append(make)
    if year:where.append("v.year=?");params.append(year)
    where_clause=" AND ".join(where)
    order=SORTS.get(sort,"v.updated_at DESC")
    offset=(page-1)*per_page
    with _connect(path) as c:
        total=c.execute(f"SELECT COUNT(*) FROM vehicle_vin_decodes v WHERE {where_clause}",params).fetchone()[0]
        rows=c.execute(f"SELECT v.id,v.vin,v.year,v.make,v.model,v.trim,v.created_at,v.updated_at FROM vehicle_vin_decodes v WHERE {where_clause} ORDER BY {order} LIMIT ? OFFSET ?",params+[per_page,offset]).fetchall()
    items=[dict(r) for r in rows]
    pages=(total+per_page-1)//per_page if per_page else 1
    return items,{"page":page,"per_page":per_page,"total":total,"pages":pages}
