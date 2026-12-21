"""Synthetic standalone reader and local-to-hosted draft handoff checks."""

import base64
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import db
import production
import server
from test_production import DatabaseTest, synthetic


class StandaloneReaderTests(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.origin = "https://signal-test.onrender.com"
        for context in (
            patch.dict(
                os.environ,
                {
                    "APP_ENV": "production",
                    "STANDALONE_PILOT": "true",
                    "RENDER": "true",
                    "ENABLE_LOCAL_GENERATION": "false",
                    "EMAIL_DELIVERY_ENABLED": "false",
                    "EDITOR_GATE_SECRET": "synthetic-editor-gate-secret-12345",
                },
            ),
            patch.object(server, "PUBLIC_URL", self.origin),
            patch.object(server, "HTTPS", True),
        ):
            context.start()
            self.addCleanup(context.stop)

    def request(self, path, data=None, authenticated=False, host=None, gate=True):
        raw = json.dumps(data).encode() if data is not None else b""
        environ = {
            "REQUEST_METHOD": "GET" if data is None else "POST",
            "PATH_INFO": path,
            "HTTP_HOST": host or "signal-test.onrender.com",
            "wsgi.url_scheme": "http",  # Managed ingress terminates TLS before the app.
            "wsgi.input": io.BytesIO(raw),
            "REMOTE_ADDR": "192.0.2.1",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(raw)),
            "HTTP_X_SIGNAL_REQUEST": "1",
            "HTTP_ORIGIN": self.origin,
        }
        if authenticated:
            environ["HTTP_COOKIE"] = "sd_session=" + server.mk_session()
        if gate:
            environ["HTTP_AUTHORIZATION"] = (
                "Basic "
                + base64.b64encode(("editor:" + os.environ["EDITOR_GATE_SECRET"]).encode()).decode()
            )
        response = []
        body = b"".join(
            production.application(
                environ, lambda status, headers: response.extend((status, dict(headers)))
            )
        )
        return int(response[0].split()[0]), body.decode(), response[1]

    def test_public_canonical_and_private_paths(self):
        identity = db.create_issue(synthetic())
        slug = db.get_issue(issue_id=identity)["slug"]
        self.assertEqual(self.request("/issue/" + slug)[0], 404)
        self.assertNotIn(slug, self.request("/sitemap.xml")[1])
        self.assertNotIn(slug, self.request("/feed.xml")[1])
        db.review(identity)
        db.approve(identity)
        db.publish(identity)
        self.assertIn(slug, self.request("/feed.xml")[1])
        for path in ("/", "/archive", "/issue/" + slug):
            status, body, _ = self.request(path)
            self.assertEqual(status, 200)
            self.assertIn(f'<link rel="canonical" href="{self.origin + path}">', body)
            self.assertNotIn("data-subscribe-form", body)
        self.assertIn('property="og:type" content="article"', self.request("/issue/" + slug)[1])
        self.assertIn("noindex,nofollow", self.request("/admin")[1])
        status, _, headers = self.request("/admin", gate=False)
        self.assertEqual(status, 401)
        self.assertIn("Basic", headers["WWW-Authenticate"])
        self.assertEqual(self.request("/api/admin/data", authenticated=True, gate=False)[0], 401)
        for path in ("/.env", "/data/signal_daily.db", "/static/../server.py"):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request("/api/admin/data")[0], 401)
        self.assertEqual(self.request("/", host="evil.example.org")[0], 400)

    def test_pilot_rejects_delivery_generation_and_portfolio(self):
        identity = db.create_issue(synthetic())
        prefix = f"/api/admin/issue/{identity}"
        for path in (
            prefix + "/authorize-publication",
            prefix + "/send",
            "/api/admin/agent/run",
            "/api/admin/publication/" + "a" * 32 + "/retry",
        ):
            self.assertEqual(self.request(path, {}, authenticated=True)[0], 403)
        self.assertEqual(self.request("/api/subscribe", {"email": "test@example.org"})[0], 503)
        self.assertNotEqual(
            self.request(prefix + "/publish", {"version": 1}, authenticated=True)[0], 200
        )
        self.assertEqual(db.get_issue(issue_id=identity)["status"], "draft")
        db.review(identity)
        db.approve(identity)
        with (
            patch.object(server.mailer, "configured", return_value=True),
            patch.object(server.Handler, "deliver") as deliver,
        ):
            version = db.get_issue(issue_id=identity)["version"]
            self.assertEqual(
                self.request(prefix + "/publish", {"version": version}, authenticated=True)[0], 200
            )
            deliver.assert_not_called()

    def test_health_does_not_create_missing_database(self):
        status, _, headers = self.request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        missing = Path(self.temp.name) / "missing.db"
        with patch.object(db, "DB_PATH", missing):
            self.assertEqual(self.request("/health")[0], 503)
        self.assertFalse(missing.exists())

    def test_waitress_never_trusts_forwarded_headers_in_pilot(self):
        from waitress.adjustments import Adjustments

        options = production.waitress_options()
        self.assertIsNone(Adjustments(**options).trusted_proxy)
        self.assertTrue(options["clear_untrusted_proxy_headers"])

    def test_storage_and_email_validation_reject_unsafe_configuration(self):
        with patch.dict(
            os.environ,
            {
                "ADMIN_PASSWORD": "synthetic-password-only",
                "SESSION_SECRET": "synthetic-session-secret-only-12345",
                "EMAIL_DELIVERY_ENABLED": "true",
            },
        ):
            with self.assertRaisesRegex(ValueError, "disable email"):
                server.validate_config()
        with patch.dict(
            os.environ,
            {"RENDER_EXTERNAL_URL": self.origin, "DATABASE_PATH": "/data/signal_daily.db"},
        ):
            with self.assertRaisesRegex(ValueError, "database must be"):
                production.validate_pilot_storage()
            with (
                patch.object(db, "DB_PATH", Path("/data/signal_daily.db").resolve()),
                patch.object(os.path, "ismount", return_value=False),
            ):
                with self.assertRaisesRegex(ValueError, "persistent disk"):
                    production.validate_pilot_storage()

    def test_storage_verification_is_cross_platform_and_fails_closed(self):
        mount = Path("/data").resolve()
        with (
            patch.dict(
                os.environ,
                {"RENDER_EXTERNAL_URL": self.origin, "DATABASE_PATH": "/data/signal_daily.db"},
            ),
            patch.object(db, "DB_PATH", mount / "signal_daily.db"),
            patch.object(type(mount), "is_mount", side_effect=NotImplementedError) as legacy,
            patch.object(os.path, "ismount", return_value=True) as is_mount,
            patch.object(os, "access", return_value=True) as access,
        ):
            production.validate_pilot_storage()
            legacy.assert_not_called()
            is_mount.assert_called_once_with(mount)
            access.assert_called_once_with(mount, os.W_OK)
            access.return_value = False
            with self.assertRaisesRegex(ValueError, "persistent disk"):
                production.validate_pilot_storage()
            access.return_value = True
            for error in (NotImplementedError, OSError):
                with self.subTest(error=error):
                    is_mount.side_effect = error
                    with self.assertRaisesRegex(ValueError, "persistent disk"):
                        production.validate_pilot_storage()
            is_mount.side_effect = None
            access.side_effect = OSError
            with self.assertRaisesRegex(ValueError, "persistent disk"):
                production.validate_pilot_storage()


class ImportRetryTests(DatabaseTest):
    def test_agent_export_only_original_draft_and_no_overwrite(self):
        from tools.export_agent_draft import export_draft

        db.start_agent_run("fixture-run", "fixture-key", "manual", "manual")
        identity = db.complete_agent_run_with_issue("fixture-run", synthetic(), {})
        destination = Path(self.temp.name) / "draft.json"
        export_draft(db.DB_PATH, "fixture-run", destination)
        payload = json.loads(destination.read_text(encoding="utf-8"))
        self.assertNotIn("status", payload)
        self.assertNotIn("id", payload)
        self.assertEqual(payload["items"][0]["url"], synthetic()["items"][0]["url"])
        with self.assertRaises(FileExistsError):
            export_draft(db.DB_PATH, "fixture-run", destination)
        db.review(identity)
        with self.assertRaises(ValueError):
            export_draft(db.DB_PATH, "fixture-run", destination.with_name("review.json"))

    def test_same_validated_payload_reuses_original_after_editor_changes(self):
        payload = synthetic()
        identity, created = db.import_draft(payload)
        self.assertTrue(created)
        db.update_issue(identity, {**payload, "title": "Editor revision"})
        db.review(identity)
        db.approve(identity)
        db.init()
        self.assertEqual(db.import_draft(payload), (identity, False))
        issue = db.get_issue(issue_id=identity)
        self.assertEqual(issue["title"], "Editor revision")
        self.assertEqual(issue["status"], "approved")
        self.assertEqual(len(db.get_issues()), 1)
        self.assertNotEqual(db.import_draft({**payload, "title": "Another draft"})[0], identity)

    def test_v4_migration_preserves_existing_draft_and_creates_receipts(self):
        identity = db.create_issue(synthetic())
        with db.connect() as conn:
            conn.execute("DROP TABLE draft_imports")
            conn.execute("PRAGMA user_version=4")
        db.init()
        db.init()
        self.assertEqual(db.get_issue(issue_id=identity)["status"], "draft")
        self.assertTrue(db.import_draft(synthetic())[1])


if __name__ == "__main__":
    unittest.main()
