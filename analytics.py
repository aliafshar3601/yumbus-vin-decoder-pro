from __future__ import annotations
import sqlite3
from datetime import datetime,timezone

def ensure(path):
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE IF NOT EXISTS daily_page_views(id INTEGER PRIMARY KEY AUTOINCREMENT,viewed_at TEXT NOT NULL,visitor_id TEXT NOT NULL,path TEXT NOT NULL)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_daily_visitors ON daily_page_views(viewed_at,visitor_id)")
def record(path,visitor_id,page):
    ensure(path)
    with sqlite3.connect(path) as c:c.execute("INSERT INTO daily_page_views(viewed_at,visitor_id,path) VALUES(?,?,?)",(datetime.now(timezone.utc).isoformat(),visitor_id,page))
def daily(path,days=30):
    ensure(path);limit=min(365,max(1,int(days)))
    with sqlite3.connect(path) as c:
        c.row_factory=sqlite3.Row;rows=c.execute("SELECT substr(viewed_at,1,10) day,COUNT(*) page_views,COUNT(DISTINCT visitor_id) unique_visitors FROM daily_page_views GROUP BY substr(viewed_at,1,10) ORDER BY day DESC LIMIT ?",(limit,)).fetchall()
    return [dict(x) for x in rows]
