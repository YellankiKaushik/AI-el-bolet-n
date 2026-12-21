"""SQLite persistence for Signal Daily. Requires Python 3.11+."""

import json
import hashlib
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from validation import canonical_url, verify_issue

DB_PATH = Path(
    os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parent / "data/signal_daily.db"))
)
if not DB_PATH.is_absolute():
    DB_PATH = Path(__file__).resolve().parent / DB_PATH
SCHEMA_VERSION = 5
PUBLICATION_JOB_UPDATE_SQL = (
    "UPDATE publication_jobs SET "
    "state=CASE WHEN ? THEN ? ELSE state END, "
    "stage=CASE WHEN ? THEN ? ELSE stage END, "
    "pr_number=CASE WHEN ? THEN ? ELSE pr_number END, "
    "pr_url=CASE WHEN ? THEN ? ELSE pr_url END, "
    "source_commit_sha=CASE WHEN ? THEN ? ELSE source_commit_sha END, "
    "merge_commit_sha=CASE WHEN ? THEN ? ELSE merge_commit_sha END, "
    "deployment_status=CASE WHEN ? THEN ? ELSE deployment_status END, "
    "deployment_url=CASE WHEN ? THEN ? ELSE deployment_url END, "
    "public_url=CASE WHEN ? THEN ? ELSE public_url END, "
    "error=CASE WHEN ? THEN ? ELSE error END, "
    "finished_at=CASE WHEN ? THEN ? ELSE finished_at END, "
    "updated_at=? WHERE id=?"
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ClosingConnection(sqlite3.Connection):
    """Commit or roll back, then close cleanly on context manager exit."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=15, factory=ClosingConnection)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=15000")
    return c


def init():
    with connect() as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError("Database schema is newer than this application; do not downgrade")
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS stories (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                published_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS issues (
                id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
                subject TEXT NOT NULL, intro TEXT NOT NULL DEFAULT '',
                closing TEXT NOT NULL DEFAULT '', items_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','review','approved','published')),
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL, published_at TEXT
            );
            CREATE TABLE IF NOT EXISTS subscribers (
                id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','active','unsubscribed')),
                verify_hash TEXT, unsubscribe_token TEXT NOT NULL,
                created_at TEXT NOT NULL, confirmed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS deliveries (
                id INTEGER PRIMARY KEY, issue_id INTEGER NOT NULL REFERENCES issues(id),
                subscriber_id INTEGER NOT NULL REFERENCES subscribers(id),
                status TEXT NOT NULL CHECK(status IN ('sending','sent','failed','uncertain')),
                error TEXT, created_at TEXT NOT NULL,
                UNIQUE(issue_id, subscriber_id)
            );
            CREATE INDEX IF NOT EXISTS ix_stories_created ON stories(created_at DESC);
            CREATE INDEX IF NOT EXISTS ix_issues_status ON issues(status, published_at DESC);
        """)
        # Versioned, transactional table rebuilds preserve existing records and foreign keys.
        if version < 1:
            db.executescript("""
                PRAGMA foreign_keys=OFF;
                BEGIN IMMEDIATE;
                CREATE TABLE issues_v1 (
                    id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
                    subject TEXT NOT NULL, intro TEXT NOT NULL DEFAULT '', closing TEXT NOT NULL DEFAULT '',
                    items_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','review','approved','published')),
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, published_at TEXT,
                    topic TEXT NOT NULL DEFAULT 'AI', version INTEGER NOT NULL DEFAULT 1);
                INSERT INTO issues_v1(id,slug,title,subject,intro,closing,items_json,status,created_at,updated_at,published_at)
                    SELECT id,slug,title,subject,intro,closing,items_json,status,created_at,updated_at,published_at FROM issues;
                DROP TABLE issues;
                ALTER TABLE issues_v1 RENAME TO issues;
                CREATE TABLE deliveries_v1 (
                    id INTEGER PRIMARY KEY, issue_id INTEGER NOT NULL REFERENCES issues(id),
                    subscriber_id INTEGER NOT NULL REFERENCES subscribers(id),
                    status TEXT NOT NULL CHECK(status IN ('sending','sent','failed','uncertain')),
                    error TEXT, created_at TEXT NOT NULL, UNIQUE(issue_id,subscriber_id));
                INSERT INTO deliveries_v1 SELECT * FROM deliveries;
                DROP TABLE deliveries;
                ALTER TABLE deliveries_v1 RENAME TO deliveries;
                ALTER TABLE subscribers ADD COLUMN verify_expires INTEGER;
                CREATE INDEX ix_issues_status ON issues(status,published_at DESC);
                PRAGMA user_version=1;
                COMMIT;
                PRAGMA foreign_keys=ON;
            """)
        db.executescript("""
            CREATE TABLE IF NOT EXISTS issue_events (
                id INTEGER PRIMARY KEY, issue_id INTEGER NOT NULL REFERENCES issues(id),
                action TEXT NOT NULL, snapshot_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS operations (
                id INTEGER PRIMARY KEY, kind TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL);
        """)
        if version < 2:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS rate_limits (
                    identity TEXT PRIMARY KEY, started INTEGER NOT NULL, attempts INTEGER NOT NULL);
                PRAGMA user_version=2;
                COMMIT;
            """)
        if version < 3:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY,
                    run_key TEXT NOT NULL,
                    attempt INTEGER NOT NULL DEFAULT 1,
                    mode TEXT NOT NULL CHECK(mode IN ('manual','scheduled','collection_only','dry_run')),
                    edition_type TEXT NOT NULL CHECK(edition_type IN ('manual','morning','evening')),
                    status TEXT NOT NULL CHECK(status IN ('running','completed','failed','skipped')),
                    scheduled INTEGER NOT NULL DEFAULT 0 CHECK(scheduled IN (0,1)),
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    issue_id INTEGER REFERENCES issues(id) ON DELETE SET NULL,
                    issue_version INTEGER,
                    summary_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS ix_agent_runs_started ON agent_runs(started_at DESC);
                CREATE INDEX IF NOT EXISTS ix_agent_runs_key_status ON agent_runs(run_key,status);
                CREATE TABLE IF NOT EXISTS agent_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_notifications (
                    id INTEGER PRIMARY KEY,
                    kind TEXT NOT NULL,
                    message TEXT NOT NULL,
                    run_id TEXT REFERENCES agent_runs(id) ON DELETE SET NULL,
                    issue_id INTEGER REFERENCES issues(id) ON DELETE SET NULL,
                    created_at TEXT NOT NULL,
                    acknowledged_at TEXT
                );
                CREATE INDEX IF NOT EXISTS ix_agent_notifications_created ON agent_notifications(created_at DESC);
                PRAGMA user_version=3;
                COMMIT;
            """)
        if version < 4:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS publication_jobs (
                    id TEXT PRIMARY KEY,
                    issue_id INTEGER NOT NULL REFERENCES issues(id),
                    requested_version INTEGER NOT NULL,
                    approved_version INTEGER NOT NULL,
                    published_version INTEGER NOT NULL,
                    approval_event_id INTEGER NOT NULL REFERENCES issue_events(id),
                    snapshot_sha256 TEXT NOT NULL,
                    authorization_phrase TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('queued','running','waiting','blocked','failed','succeeded')),
                    stage TEXT NOT NULL,
                    branch_name TEXT NOT NULL UNIQUE,
                    pr_number INTEGER,
                    pr_url TEXT,
                    source_commit_sha TEXT,
                    merge_commit_sha TEXT,
                    deployment_status TEXT NOT NULL DEFAULT 'not_started',
                    deployment_url TEXT,
                    public_url TEXT,
                    error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    finished_at TEXT,
                    UNIQUE(issue_id, approved_version)
                );
                CREATE INDEX IF NOT EXISTS ix_publication_jobs_state ON publication_jobs(state, updated_at);
                PRAGMA user_version=4;
                COMMIT;
            """)
        if version < 5:
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS draft_imports (
                    fingerprint TEXT PRIMARY KEY,
                    issue_id INTEGER NOT NULL REFERENCES issues(id),
                    created_at TEXT NOT NULL
                );
                PRAGMA user_version=5;
                COMMIT;
            """)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Database foreign-key validation failed; restore a verified backup")


def rate_limited(identity, limit, window, timestamp):
    """Atomic fixed-window limits survive restarts; identity is a keyed hash, never an IP."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM rate_limits WHERE started<=?", (timestamp - 3600,))
        record = conn.execute("SELECT * FROM rate_limits WHERE identity=?", (identity,)).fetchone()
        if record and record["started"] > timestamp - window:
            if record["attempts"] >= limit:
                return True
            conn.execute("UPDATE rate_limits SET attempts=attempts+1 WHERE identity=?", (identity,))
        else:
            if conn.execute("SELECT COUNT(*) FROM rate_limits").fetchone()[0] >= 10000:
                return True
            conn.execute("INSERT OR REPLACE INTO rate_limits VALUES(?,?,1)", (identity, timestamp))
    return False


def row(r):
    if r is None:
        return None
    out = dict(r)
    if "items_json" in out:
        out["items"] = json.loads(out.pop("items_json"))
    return out


def get_issues(published_only=False, limit=30, search="", topic="", offset=0):
    with connect() as db:
        sql = """SELECT * FROM issues WHERE (?=0 OR status='published')
            AND (?='' OR instr(lower(title),lower(?))>0 OR instr(lower(intro),lower(?))>0)
            AND (?='' OR topic=?) ORDER BY COALESCE(published_at,created_at) DESC,id DESC
            LIMIT ? OFFSET ?"""
        return [
            row(x)
            for x in db.execute(
                sql,
                (
                    int(published_only),
                    search[:120],
                    search[:120],
                    search[:120],
                    topic,
                    topic,
                    min(5000, max(1, limit)),
                    max(0, offset),
                ),
            )
        ]


def get_issue(issue_id=None, slug=None, published_only=False):
    if not issue_id and not slug:
        return None
    with connect() as db:
        q = "SELECT * FROM issues WHERE (id=? OR slug=?) AND (?=0 OR status='published')"
        return row(
            db.execute(
                q, (issue_id, slug if issue_id is None else None, int(published_only))
            ).fetchone()
        )


def get_stories(limit=80):
    with connect() as db:
        return [
            dict(x)
            for x in db.execute("SELECT * FROM stories ORDER BY created_at DESC LIMIT ?", (limit,))
        ]


def insert_stories(stories):
    inserted = 0
    with connect() as db:
        for s in stories:
            try:
                url = canonical_url(s["url"])
                cur = db.execute(
                    "INSERT OR IGNORE INTO stories(title,url,source,description,published_at,created_at) VALUES(?,?,?,?,?,?)",
                    (
                        s["title"][:240],
                        url,
                        s["source"][:100],
                        s.get("description", "")[:1200],
                        s.get("published_at", "")[:90],
                        now(),
                    ),
                )
                inserted += cur.rowcount
            except (ValueError, KeyError, sqlite3.IntegrityError):
                pass
    return inserted


def new_slug(title):
    import re

    cleaned = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "edition"
    return cleaned + "-" + secrets.token_hex(3)


def create_issue(data):
    data = verify_issue(data)
    ts = now()
    title = str(data.get("title", "Untitled edition"))[:180]
    with connect() as db:
        cur = db.execute(
            "INSERT INTO issues(slug,title,subject,intro,closing,items_json,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                new_slug(title),
                title,
                str(data.get("subject", title))[:200],
                str(data.get("intro", ""))[:2500],
                str(data.get("closing", ""))[:1200],
                json.dumps(data.get("items", [])),
                "draft",
                ts,
                ts,
            ),
        )
        issue_id = cur.lastrowid
        db.execute("UPDATE issues SET topic=? WHERE id=?", (data["topic"], issue_id))
        event(db, issue_id, "created")
        return issue_id


def update_issue(issue_id, data):
    expected = data.get("version")
    data = verify_issue(data)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        issue = db.execute("SELECT status,version FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not issue:
            raise ValueError("Edition not found")
        if issue["status"] == "published":
            raise ValueError("Published editions cannot be edited")
        if expected is not None and expected != issue["version"]:
            raise ValueError("Edition changed. Reload before saving.")
        db.execute(
            "UPDATE issues SET title=?,subject=?,intro=?,closing=?,items_json=?,status=?,updated_at=?,topic=?,version=version+1 WHERE id=?",
            (
                data["title"],
                data["subject"],
                data["intro"],
                data["closing"],
                json.dumps(data["items"]),
                "draft",
                now(),
                data["topic"],
                issue_id,
            ),
        )
        event(db, issue_id, "saved")


def approve(issue_id, version=None):
    transition(issue_id, "review", "approved", version)


def review(issue_id, version=None):
    transition(issue_id, "draft", "review", version)


def revise(issue_id, version=None):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT version FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not current:
            raise ValueError("Edition not found")
        if version is not None and (type(version) is not int or version != current["version"]):
            raise ValueError("Edition changed. Reload before requesting a revision.")
        expected = current["version"] if version is None else version
        cur = db.execute(
            "UPDATE issues SET status='draft',updated_at=?,version=version+1 "
            "WHERE id=? AND status IN ('review','approved') AND version=?",
            (now(), issue_id, expected),
        )
        if not cur.rowcount:
            raise ValueError("Only reviewed or approved editions can return to draft")
        event(db, issue_id, "revision_requested")


def reject(issue_id, version):
    """Record a human rejection and return the edition to a non-publishable draft."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT version FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not current:
            raise ValueError("Edition not found")
        if type(version) is not int or version != current["version"]:
            raise ValueError("Edition changed. Reload before rejecting this revision.")
        cur = db.execute(
            "UPDATE issues SET status='draft',updated_at=?,version=version+1 "
            "WHERE id=? AND status IN ('review','approved') AND version=?",
            (now(), issue_id, version),
        )
        if not cur.rowcount:
            raise ValueError("Only reviewed or approved editions can be rejected")
        event(db, issue_id, "rejected")


def _insert_issue(conn, data):
    ts = now()
    title = data["title"][:180]
    cur = conn.execute(
        "INSERT INTO issues(slug,title,subject,intro,closing,items_json,status,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            new_slug(title),
            title,
            data["subject"][:200],
            data["intro"][:2500],
            data["closing"][:1200],
            json.dumps(data["items"]),
            "draft",
            ts,
            ts,
        ),
    )
    issue_id = cur.lastrowid
    conn.execute("UPDATE issues SET topic=? WHERE id=?", (data["topic"], issue_id))
    event(conn, issue_id, "created")
    return issue_id


def import_draft(data):
    """Idempotent JSON handoff; a retry never overwrites an edited or approved revision."""
    payload = verify_issue(data, complete=True)
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT issue_id FROM draft_imports WHERE fingerprint=?", (fingerprint,)
        ).fetchone()
        if existing:
            return existing["issue_id"], False
        identity = _insert_issue(conn, payload)
        conn.execute("INSERT INTO draft_imports VALUES(?,?,?)", (fingerprint, identity, now()))
        return identity, True


def start_agent_run(run_id, run_key, mode, edition_type, scheduled=False, stale_seconds=1800):
    """Atomically claim the single agent slot and recover stale interrupted runs."""
    stamp = datetime.now(timezone.utc)
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        active_runs = conn.execute(
            "SELECT id,started_at FROM agent_runs WHERE status='running' ORDER BY started_at"
        ).fetchall()
        live_runs = []
        for active in active_runs:
            try:
                age = (stamp - datetime.fromisoformat(active["started_at"])).total_seconds()
            except (TypeError, ValueError):
                age = stale_seconds + 1
            if age > stale_seconds:
                conn.execute(
                    "UPDATE agent_runs SET status='failed',finished_at=?,error=? WHERE id=? AND status='running'",
                    (
                        stamp.isoformat(timespec="seconds"),
                        "Interrupted run recovered after timeout",
                        active["id"],
                    ),
                )
                _insert_agent_notification(
                    conn,
                    "execution_failed",
                    "An interrupted Signal Daily agent run was recovered after timeout.",
                    active["id"],
                )
            else:
                live_runs.append(active)
        if live_runs:
            conn.execute(
                "INSERT INTO agent_runs(id,run_key,attempt,mode,edition_type,status,scheduled,started_at,finished_at,summary_json,error) "
                "VALUES(?,?,?,?,?,'skipped',?,?,?,'{}',?)",
                (
                    run_id,
                    run_key,
                    1,
                    mode,
                    edition_type,
                    int(scheduled),
                    stamp.isoformat(timespec="seconds"),
                    stamp.isoformat(timespec="seconds"),
                    "Another agent run is still active",
                ),
            )
            return {"started": False, "reason": "busy", "run_id": run_id}

        if scheduled:
            done = conn.execute(
                "SELECT id FROM agent_runs WHERE run_key=? AND status='completed' LIMIT 1",
                (run_key,),
            ).fetchone()
            if done:
                conn.execute(
                    "INSERT INTO agent_runs(id,run_key,attempt,mode,edition_type,status,scheduled,started_at,finished_at,summary_json,error) "
                    "VALUES(?,?,?,?,?,'skipped',?,?,?,'{}',?)",
                    (
                        run_id,
                        run_key,
                        1,
                        mode,
                        edition_type,
                        int(scheduled),
                        stamp.isoformat(timespec="seconds"),
                        stamp.isoformat(timespec="seconds"),
                        "This scheduled edition already completed",
                    ),
                )
                return {"started": False, "reason": "already_completed", "run_id": run_id}
        attempt = conn.execute(
            "SELECT COALESCE(MAX(attempt),0)+1 FROM agent_runs WHERE run_key=?", (run_key,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO agent_runs(id,run_key,attempt,mode,edition_type,status,scheduled,started_at) "
            "VALUES(?,?,?,?,?,'running',?,?)",
            (
                run_id,
                run_key,
                attempt,
                mode,
                edition_type,
                int(scheduled),
                stamp.isoformat(timespec="seconds"),
            ),
        )
        return {"started": True, "reason": "started", "run_id": run_id, "attempt": attempt}


def finish_agent_run(run_id, status, summary, error="", issue_id=None, issue_version=None):
    if status not in ("completed", "failed", "skipped"):
        raise ValueError("Invalid agent run result")
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE agent_runs SET status=?,finished_at=?,summary_json=?,error=?,issue_id=?,issue_version=? "
            "WHERE id=? AND status='running'",
            (
                status,
                now(),
                json.dumps(summary, ensure_ascii=False)[:120_000],
                str(error)[:500],
                issue_id,
                issue_version,
                run_id,
            ),
        )
        if not cur.rowcount:
            raise ValueError("Agent run is no longer active")
        if status == "failed":
            _insert_agent_notification(
                conn,
                "execution_failed",
                "Signal Daily agent execution failed; open run history.",
                run_id,
            )
        if summary.get("source_errors"):
            _insert_agent_notification(
                conn,
                "source_warning",
                "Some configured news sources were unavailable.",
                run_id,
            )
        if issue_id is not None:
            _insert_agent_notification(
                conn,
                "draft_ready",
                "An unapproved Signal Daily draft is ready for review.",
                run_id,
                issue_id,
            )
        elif status == "completed" and summary.get("outcome") == "no_eligible_stories":
            _insert_agent_notification(
                conn,
                "no_stories",
                "No sufficiently fresh, relevant stories met the review threshold.",
                run_id,
            )


def complete_agent_run_with_issue(run_id, data, summary):
    """Save a new DRAFT and complete its run atomically; no approval or publish transition."""
    issue = verify_issue(data, complete=True)
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        run = conn.execute("SELECT status FROM agent_runs WHERE id=?", (run_id,)).fetchone()
        if not run or run["status"] != "running":
            raise ValueError("Agent run is no longer active")
        issue_id = _insert_issue(conn, issue)
        cur = conn.execute(
            "UPDATE agent_runs SET status='completed',finished_at=?,summary_json=?,issue_id=?,issue_version=1 "
            "WHERE id=? AND status='running'",
            (now(), json.dumps(summary, ensure_ascii=False)[:120_000], issue_id, run_id),
        )
        if not cur.rowcount:
            raise ValueError("Agent run is no longer active")
        if summary.get("source_errors"):
            _insert_agent_notification(
                conn,
                "source_warning",
                "Some configured news sources were unavailable.",
                run_id,
            )
        _insert_agent_notification(
            conn,
            "draft_ready",
            "An unapproved Signal Daily draft is ready for review.",
            run_id,
            issue_id,
        )
        return issue_id


def add_agent_notification(kind, message, run_id=None, issue_id=None):
    allowed = {
        "execution_failed",
        "source_warning",
        "draft_ready",
        "revision_ready",
        "edition_published",
        "no_stories",
        "publication_started",
        "publication_failed",
        "publication_succeeded",
        "subscriber_digest_queued",
        "subscriber_delivery_failed",
        "subscriber_delivery_skipped",
    }
    if kind not in allowed:
        raise ValueError("Unsupported agent notification")
    with connect() as conn:
        _insert_agent_notification(conn, kind, message, run_id, issue_id)


def _insert_agent_notification(conn, kind, message, run_id=None, issue_id=None):
    conn.execute(
        "INSERT INTO agent_notifications(kind,message,run_id,issue_id,created_at) VALUES(?,?,?,?,?)",
        (kind, message[:240], run_id, issue_id, now()),
    )


def acknowledge_agent_notification(identity):
    with connect() as conn:
        conn.execute(
            "UPDATE agent_notifications SET acknowledged_at=? WHERE id=? AND acknowledged_at IS NULL",
            (now(), identity),
        )


def get_agent_setting(key, default=""):
    with connect() as conn:
        row = conn.execute("SELECT value FROM agent_settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def set_agent_setting(key, value):
    with connect() as conn:
        conn.execute(
            "INSERT INTO agent_settings(key,value,updated_at) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",
            (key[:100], str(value)[:500], now()),
        )


def get_agent_runs(limit=30):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_runs ORDER BY started_at DESC,id DESC LIMIT ?",
            (min(100, max(1, limit)),),
        ).fetchall()
        result = []
        for raw in rows:
            item = dict(raw)
            try:
                item["summary"] = json.loads(item.pop("summary_json"))
            except (TypeError, ValueError):
                item["summary"] = {}
            result.append(item)
        return result


def get_agent_queue(limit=50):
    with connect() as conn:
        rows = conn.execute(
            "SELECT r.id AS run_id,r.edition_type,r.started_at,r.issue_version,r.summary_json,"
            "i.id AS issue_id,"
            "i.title,i.status,i.version,i.updated_at,i.items_json,i.topic,"
            "(SELECT e.action FROM issue_events e WHERE e.issue_id=i.id ORDER BY e.id DESC LIMIT 1) AS last_action "
            "FROM agent_runs r JOIN issues i ON i.id=r.issue_id "
            "WHERE r.issue_id IS NOT NULL AND i.status!='published' "
            "ORDER BY r.started_at DESC LIMIT ?",
            (min(100, max(1, limit)),),
        ).fetchall()
        result = []
        for item in rows:
            entry = dict(item)
            try:
                entry["agent_summary"] = json.loads(entry.pop("summary_json"))
            except (TypeError, ValueError):
                entry["agent_summary"] = {}
            entry["items"] = json.loads(entry.pop("items_json"))
            result.append(entry)
        return result


def get_agent_notifications(limit=20):
    with connect() as conn:
        return [
            dict(item)
            for item in conn.execute(
                "SELECT * FROM agent_notifications ORDER BY created_at DESC,id DESC LIMIT ?",
                (min(100, max(1, limit)),),
            )
        ]


def transition(issue_id, expected, target, version=None):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        issue = db.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not issue:
            raise ValueError("Edition not found")
        if version is not None and (type(version) is not int or version != issue["version"]):
            raise ValueError("Edition changed. Reload before continuing.")
        if issue["status"] != expected:
            raise ValueError(f"Edition must be {expected} before {target}")
        if target == "review":
            rejected = db.execute(
                "SELECT snapshot_json FROM issue_events WHERE issue_id=? AND action='rejected' "
                "ORDER BY id DESC LIMIT 1",
                (issue_id,),
            ).fetchone()
            if rejected:
                baseline = json.loads(rejected["snapshot_json"])
                current = row(issue)
                if all(
                    baseline.get(key) == current.get(key)
                    for key in ("title", "subject", "intro", "closing", "items", "topic")
                ):
                    raise ValueError(
                        "This rejected revision cannot be reviewed unchanged; edit its content first."
                    )
        verify_issue(row(issue), complete=True)
        db.execute(
            "UPDATE issues SET status=?,updated_at=?,version=version+1 WHERE id=?",
            (target, now(), issue_id),
        )
        if target == "published":
            db.execute("UPDATE issues SET published_at=? WHERE id=?", (now(), issue_id))
        event(db, issue_id, target)


def publication_snapshot_sha256(issue):
    snapshot = {
        key: issue.get(key)
        for key in ("slug", "title", "subject", "intro", "closing", "topic", "items")
    }
    canonical = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def authorize_portfolio_publication(issue_id, version, confirmation_phrase):
    """Atomically approve, publish locally, and record exact human publication authorization."""
    if confirmation_phrase != "PUBLISH TO PORTFOLIO":
        raise ValueError("Explicit portfolio publication confirmation is required")
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        issue_row = conn.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not issue_row:
            raise ValueError("Edition not found")
        issue = row(issue_row)
        if type(version) is not int:
            raise ValueError("Confirm the exact edition revision before publication")
        existing = conn.execute(
            "SELECT * FROM publication_jobs WHERE issue_id=? AND requested_version=?",
            (issue_id, version),
        ).fetchone()
        if existing:
            if existing["snapshot_sha256"] != publication_snapshot_sha256(issue):
                raise ValueError("Existing publication authorization does not match this content")
            return dict(existing)
        if issue["version"] != version:
            raise ValueError("Edition changed. Reload and review the exact edition revision.")
        verify_issue(issue, complete=True)
        if issue["status"] == "review":
            conn.execute(
                "UPDATE issues SET status='approved',updated_at=?,version=version+1 WHERE id=? AND version=?",
                (now(), issue_id, version),
            )
            approved_event_id = event(conn, issue_id, "approved")
            approved_version = version + 1
            issue = row(conn.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone())
        elif issue["status"] == "approved":
            approval = conn.execute(
                "SELECT id,snapshot_json FROM issue_events WHERE issue_id=? AND action='approved' ORDER BY id DESC LIMIT 1",
                (issue_id,),
            ).fetchone()
            approved_snapshot = json.loads(approval["snapshot_json"]) if approval else None
            if not approved_snapshot or approved_snapshot.get("version") != version:
                raise ValueError("A matching human approval snapshot is required")
            if publication_snapshot_sha256(approved_snapshot) != publication_snapshot_sha256(issue):
                raise ValueError("Approved content changed; submit the current revision for review")
            approved_event_id = approval["id"]
            approved_version = version
        else:
            raise ValueError("Only an exactly reviewed or approved revision can be published")
        snapshot_sha256 = publication_snapshot_sha256(issue)
        published_version = approved_version + 1
        conn.execute(
            "UPDATE issues SET status='published',published_at=?,updated_at=?,version=version+1 WHERE id=? AND status='approved' AND version=?",
            (now(), now(), issue_id, approved_version),
        )
        event(conn, issue_id, "published")
        job_id = secrets.token_hex(16)
        branch_name = f"signal-daily/issue-{issue_id}-v{approved_version}"
        conn.execute(
            "INSERT INTO publication_jobs(id,issue_id,requested_version,approved_version,published_version,approval_event_id,snapshot_sha256,authorization_phrase,state,stage,branch_name,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?, 'queued','authorized',?,?,?)",
            (
                job_id,
                issue_id,
                version,
                approved_version,
                published_version,
                approved_event_id,
                snapshot_sha256,
                confirmation_phrase,
                branch_name,
                now(),
                now(),
            ),
        )
        event(conn, issue_id, "publication_authorized")
        _insert_agent_notification(
            conn,
            "publication_started",
            "Portfolio publication was explicitly authorized; the release workflow has started.",
            issue_id=issue_id,
        )
        return dict(conn.execute("SELECT * FROM publication_jobs WHERE id=?", (job_id,)).fetchone())


def get_publication_job(job_id):
    with connect() as conn:
        record = conn.execute(
            "SELECT p.*,i.title AS issue_title FROM publication_jobs p JOIN issues i ON i.id=p.issue_id WHERE p.id=?",
            (job_id,),
        ).fetchone()
        return dict(record) if record else None


def get_publication_jobs(limit=20):
    with connect() as conn:
        return [
            dict(item)
            for item in conn.execute(
                "SELECT p.*,i.title AS issue_title FROM publication_jobs p JOIN issues i ON i.id=p.issue_id ORDER BY p.created_at DESC LIMIT ?",
                (min(100, max(1, limit)),),
            )
        ]


def claim_publication_job(job_id, stale_seconds=1800):
    """Claim a queued/retryable publication job without duplicating a live worker."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        job = conn.execute("SELECT * FROM publication_jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            raise ValueError("Publication job not found")
        if job["state"] == "succeeded":
            return False
        if job["state"] == "running":
            try:
                updated = datetime.fromisoformat(job["updated_at"])
                if (datetime.now(timezone.utc) - updated).total_seconds() < stale_seconds:
                    return False
            except ValueError:
                return False
        if job["state"] not in ("queued", "running", "waiting", "failed", "blocked"):
            return False
        conn.execute(
            "UPDATE publication_jobs SET state='running',error='',updated_at=? WHERE id=?",
            (now(), job_id),
        )
        return True


def update_publication_job(job_id, **updates):
    allowed = {
        "state",
        "stage",
        "pr_number",
        "pr_url",
        "source_commit_sha",
        "merge_commit_sha",
        "deployment_status",
        "deployment_url",
        "public_url",
        "error",
        "finished_at",
    }
    if not updates or set(updates) - allowed:
        raise ValueError("Invalid publication job update")
    if "state" in updates and updates["state"] not in (
        "queued",
        "running",
        "waiting",
        "blocked",
        "failed",
        "succeeded",
    ):
        raise ValueError("Invalid publication job state")
    fields = (
        "state",
        "stage",
        "pr_number",
        "pr_url",
        "source_commit_sha",
        "merge_commit_sha",
        "deployment_status",
        "deployment_url",
        "public_url",
        "error",
        "finished_at",
    )
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        before = conn.execute(
            "SELECT state,issue_id FROM publication_jobs WHERE id=?", (job_id,)
        ).fetchone()
        if not before:
            raise ValueError("Publication job not found")
        values = []
        for field in fields:
            value = updates.get(field)
            if field in ("error", "public_url", "deployment_url", "pr_url") and value is not None:
                value = str(value)[:2000]
            values.extend((field in updates, value))
        conn.execute(
            PUBLICATION_JOB_UPDATE_SQL,
            (*values, now(), job_id),
        )
        new_state = updates.get("state")
        if new_state in ("failed", "blocked") and before["state"] != new_state:
            _insert_agent_notification(
                conn,
                "publication_failed",
                "Portfolio publication needs recovery; see the publication status in the AI Agent dashboard.",
                issue_id=before["issue_id"],
            )
        elif new_state == "succeeded" and before["state"] != "succeeded":
            _insert_agent_notification(
                conn,
                "publication_succeeded",
                "Signal Daily was published to the portfolio.",
                issue_id=before["issue_id"],
            )


def retry_publication_job(job_id):
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        result = conn.execute(
            "UPDATE publication_jobs SET state='queued',error='',updated_at=? WHERE id=? AND state IN ('failed','blocked','waiting')",
            (now(), job_id),
        )
        return result.rowcount == 1


def touch_publication_job(job_id):
    """Keep a long-running but live release worker from being reclaimed as stale."""
    with connect() as conn:
        conn.execute(
            "UPDATE publication_jobs SET updated_at=? WHERE id=? AND state='running'",
            (now(), job_id),
        )


def publish(issue_id, version=None):
    transition(issue_id, "approved", "published", version)


def event(conn, issue_id, action):
    snapshot = row(conn.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone())
    cursor = conn.execute(
        "INSERT INTO issue_events(issue_id,action,snapshot_json,created_at) VALUES(?,?,?,?)",
        (issue_id, action, json.dumps(snapshot), now()),
    )
    return cursor.lastrowid


def history(issue_id):
    with connect() as conn:
        return [
            dict(x)
            for x in conn.execute(
                "SELECT id,action,created_at FROM issue_events WHERE issue_id=? ORDER BY id DESC LIMIT 100",
                (issue_id,),
            )
        ]


def log_operation(kind, detail):
    with connect() as conn:
        conn.execute(
            "INSERT INTO operations(kind,detail,created_at) VALUES(?,?,?)",
            (kind, str(detail)[:500], now()),
        )


def stats():
    with connect() as db:
        return {
            "stories": db.execute("SELECT COUNT(*) FROM stories").fetchone()[0],
            "drafts": db.execute(
                "SELECT COUNT(*) FROM issues WHERE status!='published'"
            ).fetchone()[0],
            "published": db.execute(
                "SELECT COUNT(*) FROM issues WHERE status='published'"
            ).fetchone()[0],
            "subscribers": db.execute(
                "SELECT COUNT(*) FROM subscribers WHERE status='active'"
            ).fetchone()[0],
            "pending": db.execute(
                "SELECT COUNT(*) FROM subscribers WHERE status='pending'"
            ).fetchone()[0],
        }


def delivery_targets(issue_id, limit=100):
    with connect() as db:
        return [
            dict(x)
            for x in db.execute(
                """SELECT s.id,s.email,s.unsubscribe_token FROM subscribers s
              LEFT JOIN deliveries d ON d.subscriber_id=s.id AND d.issue_id=? AND d.status IN ('sending','sent','uncertain')
              WHERE s.status='active' AND d.id IS NULL ORDER BY s.id LIMIT ?""",
                (issue_id, min(100, max(1, limit))),
            )
        ]


def delivery_target_count(issue_id):
    with connect() as conn:
        return conn.execute(
            """SELECT COUNT(*) FROM subscribers s LEFT JOIN deliveries d
            ON d.subscriber_id=s.id AND d.issue_id=? AND d.status IN ('sending','sent','uncertain')
            WHERE s.status='active' AND d.id IS NULL""",
            (issue_id,),
        ).fetchone()[0]


def record_delivery(issue_id, subscriber_id, status, error=None):
    with connect() as db:
        db.execute(
            """INSERT INTO deliveries(issue_id,subscriber_id,status,error,created_at) VALUES(?,?,?,?,?)
            ON CONFLICT(issue_id,subscriber_id) DO UPDATE SET status=excluded.status,error=excluded.error,created_at=excluded.created_at""",
            (issue_id, subscriber_id, status, (error or "")[:400], now()),
        )


def claim_delivery(issue_id, subscriber_id):
    """Reserve once under SQLite's write lock, including across processes."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute(
            "SELECT 1 FROM issues WHERE id=? AND status='published'", (issue_id,)
        ).fetchone():
            raise ValueError("Publish the approved edition before delivery")
        if not conn.execute(
            "SELECT 1 FROM subscribers WHERE id=? AND status='active'", (subscriber_id,)
        ).fetchone():
            return False
        cur = conn.execute(
            """INSERT INTO deliveries(issue_id,subscriber_id,status,error,created_at) VALUES(?,?,'sending','',?)
            ON CONFLICT(issue_id,subscriber_id) DO UPDATE SET status='sending',error='',created_at=excluded.created_at
            WHERE deliveries.status='failed' """,
            (issue_id, subscriber_id, now()),
        )
        return bool(cur.rowcount)
