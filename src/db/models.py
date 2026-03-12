"""SQLite schema and access for jobs and leads."""

import re
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse, parse_qs

# Default DB path relative to project root
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "leadloom.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_id TEXT,
    title TEXT NOT NULL,
    company_name TEXT,
    company_url TEXT,
    location TEXT,
    description_raw TEXT,
    url TEXT NOT NULL,
    scraped_at TEXT NOT NULL,
    UNIQUE(source, external_id)
);

CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    lead_type TEXT NOT NULL,
    inferred_need TEXT,
    company_name TEXT,
    job_title TEXT NOT NULL,
    source TEXT NOT NULL,
    url TEXT,
    location TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id),
    UNIQUE(job_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_source ON jobs(source);
CREATE INDEX IF NOT EXISTS idx_jobs_scraped_at ON jobs(scraped_at);
CREATE INDEX IF NOT EXISTS idx_leads_lead_type ON leads(lead_type);
CREATE INDEX IF NOT EXISTS idx_leads_source ON leads(source);
CREATE INDEX IF NOT EXISTS idx_leads_company ON leads(company_name);
CREATE INDEX IF NOT EXISTS idx_leads_created_at ON leads(created_at);
"""


def get_db(path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a connection to the SQLite database. Creates data dir and DB if needed."""
    db_path = path or DEFAULT_DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def clear_db(conn: Optional[sqlite3.Connection] = None) -> None:
    """Delete all jobs and leads. Leaves tables and schema in place."""
    if conn is None:
        conn = get_db()
        try:
            conn.execute("DELETE FROM leads")
            conn.execute("DELETE FROM jobs")
            conn.commit()
        finally:
            conn.close()
    else:
        conn.execute("DELETE FROM leads")
        conn.execute("DELETE FROM jobs")
        conn.commit()


def init_db(conn: Optional[sqlite3.Connection] = None) -> None:
    """Create tables and indexes if they do not exist. Adds location to leads if missing (migration)."""
    if conn is None:
        conn = get_db()
        try:
            conn.executescript(SCHEMA)
            conn.commit()
            _migrate_add_lead_location(conn)
        finally:
            conn.close()
    else:
        conn.executescript(SCHEMA)
        conn.commit()
        _migrate_add_lead_location(conn)


def _normalize_job_key(source: str, url: str, external_id: Optional[str]) -> str:
    """Return a stable key for deduplication. Same listing => same key across runs and URL variants."""
    if external_id and str(external_id).strip():
        return str(external_id).strip()
    if not url or not url.strip():
        return ""
    url = url.strip()
    if source == "indeed":
        m = re.search(r"[?&]jk=([^&]+)", url)
        if m:
            return m.group(1)
        parsed = urlparse(url)
        return parsed.path or url
    if source == "linkedin":
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        if "currentJobId" in qs:
            return str(qs["currentJobId"][0])
        return (parsed.path or url).rstrip("/") or url
    if source == "platsbanken":
        m = re.search(r"/annonser/(\d+)", url)
        return m.group(1) if m else (urlparse(url).path or url).rstrip("/") or url
    if source in ("jobbsafari", "ework"):
        parsed = urlparse(url)
        path = (parsed.path or "").rstrip("/")
        if "/jobb/" in path:
            return path.lstrip("/") or url
        return (parsed.path or url).rstrip("/") or url
    parsed = urlparse(url)
    return (parsed.path or url).rstrip("/") or url


def _migrate_add_lead_location(conn: sqlite3.Connection) -> None:
    """Add location column and index to leads if missing (for existing DBs)."""
    cur = conn.execute("PRAGMA table_info(leads)")
    columns = [row[1] for row in cur.fetchall()]
    if "location" not in columns:
        conn.execute("ALTER TABLE leads ADD COLUMN location TEXT")
        conn.commit()
    conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_location ON leads(location)")
    conn.commit()


def insert_job(
    conn: sqlite3.Connection,
    source: str,
    title: str,
    url: str,
    external_id: Optional[str] = None,
    company_name: Optional[str] = None,
    company_url: Optional[str] = None,
    location: Optional[str] = None,
    description_raw: Optional[str] = None,
    *,
    commit: bool = True,
) -> int:
    """Insert a job row. On conflict (source, external_id) update; returns job id or existing id."""
    scraped_at = datetime.utcnow().isoformat() + "Z"
    ext_id = _normalize_job_key(source, url, external_id) or url or ""
    conn.execute(
        """
        INSERT INTO jobs (source, external_id, title, company_name, company_url, location, description_raw, url, scraped_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source, external_id) DO UPDATE SET
            title = excluded.title,
            company_name = excluded.company_name,
            company_url = excluded.company_url,
            location = excluded.location,
            description_raw = excluded.description_raw,
            url = excluded.url,
            scraped_at = excluded.scraped_at
        """,
        (source, ext_id, title, company_name, company_url, location, description_raw, url, scraped_at),
    )
    if commit:
        conn.commit()
    cur = conn.execute("SELECT id FROM jobs WHERE source = ? AND external_id = ?", (source, ext_id))
    row = cur.fetchone()
    return row[0] if row else 0


def upsert_lead(
    conn: sqlite3.Connection,
    job_id: int,
    lead_type: str,
    inferred_need: Optional[str],
    company_name: Optional[str],
    job_title: str,
    source: str,
    url: Optional[str],
    location: Optional[str] = None,
    *,
    commit: bool = True,
) -> int:
    """Insert or replace a lead for the given job_id. Returns lead id."""
    created_at = datetime.utcnow().isoformat() + "Z"
    conn.execute(
        """
        INSERT INTO leads (job_id, lead_type, inferred_need, company_name, job_title, source, url, location, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(job_id) DO UPDATE SET
            lead_type = excluded.lead_type,
            inferred_need = excluded.inferred_need,
            company_name = excluded.company_name,
            job_title = excluded.job_title,
            source = excluded.source,
            url = excluded.url,
            location = excluded.location,
            created_at = excluded.created_at
        """,
        (job_id, lead_type, inferred_need, company_name, job_title, source, url or "", location or "", created_at),
    )
    if commit:
        conn.commit()
    cur = conn.execute("SELECT id FROM leads WHERE job_id = ?", (job_id,))
    row = cur.fetchone()
    return row[0] if row else 0


def query_leads(
    conn: sqlite3.Connection,
    lead_type: Optional[str] = None,
    source: Optional[str] = None,
    company_search: Optional[str] = None,
    location_search: Optional[str] = None,
    job_title_search: Optional[str] = None,
    inferred_need: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[sqlite3.Row]:
    """Return leads with optional filters and pagination."""
    conditions = []
    params = []
    if lead_type:
        conditions.append("l.lead_type = ?")
        params.append(lead_type)
    if source:
        conditions.append("l.source = ?")
        params.append(source)
    if company_search:
        conditions.append("l.company_name LIKE ?")
        params.append(f"%{company_search}%")
    if location_search:
        conditions.append("l.location LIKE ?")
        params.append(f"%{location_search}%")
    if job_title_search:
        conditions.append("l.job_title LIKE ?")
        params.append(f"%{job_title_search}%")
    if inferred_need:
        conditions.append("l.inferred_need = ?")
        params.append(inferred_need)
    if date_from:
        conditions.append("l.created_at >= ?")
        params.append(date_from)
    if date_to:
        conditions.append("l.created_at <= ?")
        params.append(date_to)
    where = " AND ".join(conditions) if conditions else "1=1"
    params.extend([limit, offset])
    cur = conn.execute(
        f"""
        SELECT l.id, l.job_id, l.lead_type, l.inferred_need, l.company_name, l.job_title, l.source, l.url, l.location, l.created_at
        FROM leads l
        WHERE {where}
        ORDER BY l.created_at DESC
        LIMIT ? OFFSET ?
        """,
        params,
    )
    return cur.fetchall()


def count_leads(
    conn: sqlite3.Connection,
    lead_type: Optional[str] = None,
    source: Optional[str] = None,
    company_search: Optional[str] = None,
    location_search: Optional[str] = None,
    job_title_search: Optional[str] = None,
    inferred_need: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> int:
    """Return total count of leads matching the same filters."""
    conditions = []
    params = []
    if lead_type:
        conditions.append("lead_type = ?")
        params.append(lead_type)
    if source:
        conditions.append("source = ?")
        params.append(source)
    if company_search:
        conditions.append("company_name LIKE ?")
        params.append(f"%{company_search}%")
    if location_search:
        conditions.append("location LIKE ?")
        params.append(f"%{location_search}%")
    if job_title_search:
        conditions.append("job_title LIKE ?")
        params.append(f"%{job_title_search}%")
    if inferred_need:
        conditions.append("inferred_need = ?")
        params.append(inferred_need)
    if date_from:
        conditions.append("created_at >= ?")
        params.append(date_from)
    if date_to:
        conditions.append("created_at <= ?")
        params.append(date_to)
    where = " AND ".join(conditions) if conditions else "1=1"
    cur = conn.execute(f"SELECT COUNT(*) FROM leads WHERE {where}", params)
    return cur.fetchone()[0]
