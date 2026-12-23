"""Exercise reader consent in Chromium with a temporary database and intercepted mail."""

import json
import os
import shutil
import subprocess  # nosec B404
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import db
import mailer
import server

EMAIL = "browser-consent@example.org"


def main():
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node is required for the browser consent test")
    with tempfile.TemporaryDirectory(prefix="signal-consent-") as directory:
        location = Path(directory)
        capture = location / "captured.json"
        with (
            patch.object(db, "DB_PATH", location / "consent.sqlite3"),
            patch.dict(
                os.environ,
                {
                    "STANDALONE_PILOT": "false",
                    "STATIC_PUBLICATION_MODE": "false",
                    "EMAIL_DELIVERY_ENABLED": "false",
                    "ENABLE_LOCAL_GENERATION": "false",
                },
            ),
            patch.object(mailer, "configured", return_value=True),
            patch.object(server.Handler, "log_message"),
        ):
            db.init()
            with server.BoundedHTTPServer(("127.0.0.1", 0), server.Handler) as http:
                base = f"http://127.0.0.1:{http.server_port}"

                def intercept(recipient, subject, text, *_args, **_kwargs):
                    if recipient != EMAIL or subject != "Confirm your Signal Daily subscription":
                        raise AssertionError("Unexpected mail request in isolated consent fixture")
                    with db.connect() as conn:
                        row = conn.execute(
                            "SELECT status,unsubscribe_token FROM subscribers WHERE email=?",
                            (EMAIL,),
                        ).fetchone()
                    if not row or row["status"] != "pending":
                        raise AssertionError("Signup did not create pending consent")
                    capture.write_text(
                        json.dumps(
                            {
                                "confirm": text.split("opening: ", 1)[1],
                                "unsubscribe": base + "/unsubscribe/" + row["unsubscribe_token"],
                            }
                        ),
                        encoding="utf-8",
                    )

                with (
                    patch.object(server, "PUBLIC_URL", base),
                    patch.object(mailer, "send", side_effect=intercept) as send,
                ):
                    worker = threading.Thread(target=http.serve_forever, daemon=True)
                    worker.start()
                    try:
                        subprocess.run(  # nosec B603
                            [node, str(ROOT / "tools/consent_browser.cjs"), base, str(capture)],
                            cwd=ROOT,
                            check=True,
                            timeout=120,
                        )
                        with db.connect() as conn:
                            row = conn.execute(
                                "SELECT email,status,verify_hash FROM subscribers"
                            ).fetchall()
                        if len(row) != 1 or row[0]["email"] != EMAIL:
                            raise AssertionError("Unexpected fixture subscriber count")
                        if row[0]["status"] != "unsubscribed" or row[0]["verify_hash"] is not None:
                            raise AssertionError("Unsubscribe did not clear consent")
                        if send.call_count != 1:
                            raise AssertionError("Unexpected intercepted mail count")
                        print(
                            "Consent database and intercepted mail PASS (no SMTP or external requests)"
                        )
                    finally:
                        http.shutdown()
                        worker.join(timeout=5)


if __name__ == "__main__":
    main()
