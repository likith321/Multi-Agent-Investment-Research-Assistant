"""Simple SQLite audit trail for every pipeline run.
Each row records which agent acted, in which run, and how long it took.
Old databases gain the new columns automatically so upgrades never crash.
"""
import sqlite3
import time
DB_PATH = "audit.db"


def _connect():
    """Open the audit database and make sure the full schema exists."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT DEFAULT '',
        ticker TEXT DEFAULT '',
        agent TEXT DEFAULT '',
        message TEXT DEFAULT '',
        timestamp REAL DEFAULT 0,
        duration_ms INTEGER DEFAULT 0
    )
    """)
    # Migrate databases created by the older two-column schema.
    existing = {row[1] for row in conn.execute("PRAGMA table_info(audit_logs)")}
    for column in ("run_id TEXT DEFAULT ''", "ticker TEXT DEFAULT ''",
                   "timestamp REAL DEFAULT 0", "duration_ms INTEGER DEFAULT 0"):
        if column.split()[0] not in existing:
            conn.execute(f"ALTER TABLE audit_logs ADD COLUMN {column}")
    conn.commit()
    return conn


def save_audit(agent, message, run_id="", ticker="", duration_ms=0):
    """Append one audit row for an agent's completed step."""
    conn = _connect()
    conn.execute(
        "INSERT INTO audit_logs (run_id, ticker, agent, message, timestamp, duration_ms)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, ticker, agent, message, time.time(), duration_ms),
    )
    conn.commit()
    conn.close()


def get_audit_trail(run_id):
    """Return every audit row for one run, oldest first."""
    conn = _connect()
    rows = conn.execute(
        "SELECT run_id, ticker, agent, message, timestamp, duration_ms"
        " FROM audit_logs WHERE run_id = ? ORDER BY id",
        (run_id,),
    ).fetchall()
    conn.close()
    keys = ("run_id", "ticker", "agent", "message", "timestamp", "duration_ms")
    return [dict(zip(keys, row)) for row in rows]


def save_report_run(result, audit_rows):
    """Save one finished run so the History page can list and reopen it."""
    import json

    conn = _connect()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS report_runs (
        run_id TEXT PRIMARY KEY,
        ticker TEXT DEFAULT '',
        finished_at REAL DEFAULT 0,
        research_leaning TEXT DEFAULT '',
        evidence_strength TEXT DEFAULT '',
        result_json TEXT DEFAULT '{}',
        audit_json TEXT DEFAULT '[]'
    )
    """)
    # Migrate databases created with the old recommendation/confidence columns.
    existing = {row[1] for row in conn.execute("PRAGMA table_info(report_runs)")}
    for column in ("research_leaning TEXT DEFAULT ''", "evidence_strength TEXT DEFAULT ''"):
        if column.split()[0] not in existing:
            conn.execute(f"ALTER TABLE report_runs ADD COLUMN {column}")
    report = result.get("report") or {}
    conn.execute(
        "INSERT OR REPLACE INTO report_runs"
        " (run_id, ticker, finished_at, research_leaning, evidence_strength, result_json, audit_json)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (result.get("run_id", ""), result.get("ticker", ""), time.time(),
         report.get("research_leaning", ""), result.get("evidence_strength", ""),
         json.dumps(result), json.dumps(audit_rows)),
    )
    conn.commit()
    conn.close()


def list_report_runs(limit: int = 20):
    """List past runs, newest first: ticker, date, leaning and strength."""
    conn = _connect()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS report_runs (
        run_id TEXT PRIMARY KEY,
        ticker TEXT DEFAULT '',
        finished_at REAL DEFAULT 0,
        research_leaning TEXT DEFAULT '',
        evidence_strength TEXT DEFAULT '',
        result_json TEXT DEFAULT '{}',
        audit_json TEXT DEFAULT '[]'
    )
    """)
    existing = {row[1] for row in conn.execute("PRAGMA table_info(report_runs)")}
    for column in ("research_leaning TEXT DEFAULT ''", "evidence_strength TEXT DEFAULT ''"):
        if column.split()[0] not in existing:
            conn.execute(f"ALTER TABLE report_runs ADD COLUMN {column}")
    rows = conn.execute(
        "SELECT run_id, ticker, finished_at, research_leaning, evidence_strength"
        " FROM report_runs ORDER BY finished_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    keys = ("run_id", "ticker", "finished_at", "research_leaning", "evidence_strength")
    return [dict(zip(keys, row)) for row in rows]


def get_report_run(run_id):
    """Reopen one saved run: the full result plus its audit rows."""
    import json

    conn = _connect()
    row = conn.execute(
        "SELECT result_json, audit_json FROM report_runs WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    conn.close()
    if not row:
        return None, []
    return json.loads(row[0]), json.loads(row[1])


def clear_all_history():
    """Wipe all audit logs and report runs from the database."""
    conn = _connect()
    conn.execute("DROP TABLE IF EXISTS audit_logs")
    conn.execute("DROP TABLE IF EXISTS report_runs")
    conn.commit()
    conn.close()
    _connect()

