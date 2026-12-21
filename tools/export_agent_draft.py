"""Export a completed local agent run's original draft for authenticated JSON import."""

import argparse
import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import load_env
from validation import verify_issue


def export_draft(database, run_id, output):
    database = Path(database).resolve(strict=True)
    output = Path(output).resolve()
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        issue = conn.execute(
            "SELECT i.* FROM agent_runs r JOIN issues i ON r.issue_id=i.id "
            "WHERE r.id=? AND r.status='completed' AND i.status='draft' AND r.issue_version=i.version",
            (run_id,),
        ).fetchone()
    if not issue:
        raise ValueError("Run has no unchanged, unapproved draft available for export")
    payload = verify_issue({**dict(issue), "items": json.loads(issue["items_json"])}, complete=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return output


def main():
    load_env()
    import db

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-id", required=True, help="Completed run ID from the local agent history"
    )
    parser.add_argument(
        "--output", required=True, help="New file under your ignored local-drafts directory"
    )
    args = parser.parse_args()
    output = export_draft(db.DB_PATH, args.run_id, args.output)
    print(f"Unapproved draft saved to {output}. Import through the authenticated editor.")


if __name__ == "__main__":
    main()
