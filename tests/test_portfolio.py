import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import db
import feeds
from tools.publish_portfolio import export, public_edition
from tools.buttondown_draft import (
    create_draft,
    draft_payload,
    publish_verified_edition,
    send_test,
)


class TestPortfolio(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous = db.DB_PATH
        db.DB_PATH = Path(self.temp.name) / "test.db"
        db.init()
        self.portfolio = Path(self.temp.name) / "portfolio"
        self.catalog = self.portfolio / "src" / "data" / "newsletters.json"
        self.catalog.parent.mkdir(parents=True)
        (self.portfolio / "public").mkdir()
        (self.portfolio / "public" / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            "<url><loc>https://kaaush.vercel.app/</loc></url>"
            "<url><loc>https://kaaush.vercel.app/newsletter</loc></url>"
            "</urlset>",
            encoding="utf-8",
        )
        self.issue = db.create_issue(
            {
                "title": "Fictional open models",
                "subject": "Fixture",
                "intro": "Fictional intro",
                "closing": "Fixture only",
                "items": [
                    {
                        "headline": "Fictional model",
                        "summary": "A fictional release",
                        "why": "A fixture",
                        "source": "Example",
                        "url": "https://example.org/source",
                    }
                ],
            }
        )

    def tearDown(self):
        db.DB_PATH = self.previous
        self.temp.cleanup()

    def authorize(self):
        version = db.get_issue(issue_id=self.issue)["version"]
        db.review(self.issue, version)
        reviewed = db.get_issue(issue_id=self.issue)["version"]
        job = db.authorize_portfolio_publication(self.issue, reviewed, "PUBLISH TO PORTFOLIO")
        return job["published_version"], job["id"]

    def test_requires_approval_and_publication(self):
        with self.assertRaises(ValueError):
            public_edition(db.DB_PATH, self.issue, 1, "0" * 32)
        db.review(self.issue, 1)
        db.approve(self.issue, 2)
        with self.assertRaises(ValueError):
            public_edition(db.DB_PATH, self.issue, 3, "0" * 32)

    def test_export_public_allowlist_duplicate_and_stale(self):
        version, job_id = self.authorize()
        destination = self.catalog
        self.assertTrue(export(db.DB_PATH, self.issue, version, job_id, destination))
        self.assertFalse(export(db.DB_PATH, self.issue, version, job_id, destination))
        with self.assertRaises(ValueError):
            export(db.DB_PATH, self.issue, version - 1, job_id, destination)
        edition = json.loads(destination.read_text())[0]
        self.assertNotIn("subject", edition)
        self.assertNotIn("source_description", edition["items"][0])
        self.assertEqual(
            set(edition),
            {"id", "version", "slug", "publishedAt", "title", "topic", "intro", "closing", "items"},
        )
        sitemap = (self.portfolio / "public" / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn(f"https://kaaush.vercel.app/newsletter/{edition['slug']}", sitemap)

    def test_export_requires_exact_job_and_approval_snapshot(self):
        version, job_id = self.authorize()
        with self.assertRaisesRegex(ValueError, "authorization"):
            public_edition(db.DB_PATH, self.issue, version, "0" * 32)
        with self.assertRaisesRegex(ValueError, "authorization job"):
            from tools.publish_portfolio import export

            export(db.DB_PATH, self.issue, version, "", self.catalog)
        with db.connect() as conn:
            conn.execute(
                "UPDATE publication_jobs SET snapshot_sha256=? WHERE id=?",
                ("0" * 64, job_id),
            )
        with self.assertRaisesRegex(ValueError, "approved human review snapshot"):
            public_edition(db.DB_PATH, self.issue, version, job_id)

    def test_sitemap_rejects_xml_entities_and_oversized_files(self):
        from tools.publish_portfolio import _updated_sitemap

        path = self.portfolio / "public" / "sitemap.xml"
        path.write_text(
            '<!DOCTYPE urlset [<!ENTITY x "expanded">]>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"/>',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "DTD or entities"):
            _updated_sitemap(path, [])
        path.write_bytes(b" " * 2_000_001)
        with self.assertRaisesRegex(ValueError, "2 MB safety limit"):
            _updated_sitemap(path, [])

    def test_topic_rank_insufficient_and_validation(self):
        records = [
            {"title": "Open source models", "description": ""},
            {"title": "Unrelated hardware", "description": "models"},
            {"title": "Unrelated", "description": ""},
        ]
        self.assertEqual(feeds.rank_topic(records, "open-source models"), records[:2])
        self.assertEqual(feeds.rank_topic(records, "biochemistry"), [])
        with self.assertRaises(ValueError):
            feeds.rank_topic(records, ["invalid"])

    def test_provider_draft_no_send_and_duplicate_reservation(self):
        version, job_id = self.authorize()
        edition = public_edition(db.DB_PATH, self.issue, version, job_id)
        ledger = Path(self.temp.name) / "provider.json"
        with patch(
            "tools.buttondown_draft.request", return_value={"id": "fixture", "status": "draft"}
        ) as provider:
            self.assertEqual(create_draft(edition, ledger), "fixture")
            with self.assertRaises(FileExistsError):
                create_draft(edition, ledger)
            self.assertEqual(provider.call_count, 1)
            self.assertEqual(provider.call_args.args[2]["status"], "draft")
        self.assertIn("https://kaaush.vercel.app/newsletter/", draft_payload(edition)["body"])
        self.assertIn('href="https://example.org/source"', draft_payload(edition)["body"])

    def test_provider_ambiguous_failure_keeps_reservation(self):
        version, job_id = self.authorize()
        edition = public_edition(db.DB_PATH, self.issue, version, job_id)
        ledger = Path(self.temp.name) / "uncertain.json"
        with patch("tools.buttondown_draft.request", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                create_draft(edition, ledger)
        self.assertTrue(ledger.exists())

    def test_single_mailbox_preview_requires_enablement(self):
        with patch.dict("os.environ", {"BUTTONDOWN_TEST_SEND_ENABLED": "false"}):
            with self.assertRaises(ValueError):
                send_test("fixture", Path(self.temp.name) / "test-send")
        with (
            patch.dict(
                "os.environ",
                {
                    "BUTTONDOWN_TEST_SEND_ENABLED": "true",
                    "BUTTONDOWN_TEST_EMAIL": "owner@example.org",
                },
            ),
            patch("tools.buttondown_draft.reconcile", return_value={"status": "draft"}),
            patch("tools.buttondown_draft.request", return_value={}) as provider,
        ):
            reservation = Path(self.temp.name) / "test-send"
            send_test("fixture", reservation)
            self.assertEqual(provider.call_args.args[2], {"recipients": ["owner@example.org"]})
            with self.assertRaises(FileExistsError):
                send_test("fixture", reservation)

    def test_verified_publication_queues_one_digest_once_per_ist_day(self):
        version, job_id = self.authorize()
        edition = public_edition(db.DB_PATH, self.issue, version, job_id)
        permalink = "https://kaaush.vercel.app/newsletter/" + edition["slug"]
        outbox = Path(self.temp.name) / "outbox"
        with (
            patch.dict(
                "os.environ",
                {"BUTTONDOWN_AUTO_SEND": "true", "BUTTONDOWN_API_KEY": "fixture-key"},
            ),
            patch(
                "tools.buttondown_draft.request",
                side_effect=[
                    {"id": "em_fixture", "status": "draft"},
                    {"id": "em_fixture", "status": "about_to_send"},
                ],
            ) as provider,
        ):
            first = publish_verified_edition(edition, permalink, outbox)
            second = publish_verified_edition(edition, permalink, outbox)
        self.assertEqual(first["status"], "queued")
        self.assertEqual(second["status"], "queued")
        self.assertEqual(provider.call_count, 2)
        self.assertEqual(provider.call_args.args[1], "emails/em_fixture/publish")

    def test_verified_publication_never_retries_an_ambiguous_provider_send(self):
        version, job_id = self.authorize()
        edition = public_edition(db.DB_PATH, self.issue, version, job_id)
        permalink = "https://kaaush.vercel.app/newsletter/" + edition["slug"]
        outbox = Path(self.temp.name) / "outbox"
        with (
            patch.dict(
                "os.environ",
                {"BUTTONDOWN_AUTO_SEND": "true", "BUTTONDOWN_API_KEY": "fixture-key"},
            ),
            patch(
                "tools.buttondown_draft.request",
                side_effect=[{"id": "em_uncertain", "status": "draft"}, TimeoutError],
            ) as provider,
        ):
            with self.assertRaises(TimeoutError):
                publish_verified_edition(edition, permalink, outbox)
            with patch(
                "tools.buttondown_draft.reconcile", return_value={"status": "draft"}
            ):
                result = publish_verified_edition(edition, permalink, outbox)
        self.assertEqual(result["status"], "needs_reconciliation")
        self.assertEqual(provider.call_count, 2)

    def test_verified_publication_enforces_one_digest_per_ist_day(self):
        first_version, first_job = self.authorize()
        first = public_edition(db.DB_PATH, self.issue, first_version, first_job)
        second_issue = db.create_issue(
            {
                "title": "Second fixture",
                "subject": "Fixture",
                "intro": "Second fictional intro",
                "closing": "Fixture only",
                "items": [
                    {
                        "headline": "Second fictional model",
                        "summary": "Another fictional release",
                        "why": "A fixture",
                        "source": "Example",
                        "url": "https://example.org/second-source",
                    }
                ],
            }
        )
        db.review(second_issue, 1)
        second_version = db.get_issue(issue_id=second_issue)["version"]
        second_job = db.authorize_portfolio_publication(
            second_issue, second_version, "PUBLISH TO PORTFOLIO"
        )
        second = public_edition(
            db.DB_PATH, second_issue, second_job["published_version"], second_job["id"]
        )
        outbox = Path(self.temp.name) / "outbox"
        with (
            patch.dict(
                "os.environ",
                {"BUTTONDOWN_AUTO_SEND": "true", "BUTTONDOWN_API_KEY": "fixture-key"},
            ),
            patch(
                "tools.buttondown_draft.request",
                side_effect=[
                    {"id": "em_first", "status": "draft"},
                    {"id": "em_first", "status": "about_to_send"},
                ],
            ) as provider,
        ):
            first_result = publish_verified_edition(
                first, "https://kaaush.vercel.app/newsletter/" + first["slug"], outbox
            )
            second_result = publish_verified_edition(
                second, "https://kaaush.vercel.app/newsletter/" + second["slug"], outbox
            )
        self.assertEqual(first_result["status"], "queued")
        self.assertEqual(second_result["status"], "daily_limit_reached")
        self.assertEqual(provider.call_count, 2)

    def test_verified_publication_is_off_by_default(self):
        version, job_id = self.authorize()
        edition = public_edition(db.DB_PATH, self.issue, version, job_id)
        permalink = "https://kaaush.vercel.app/newsletter/" + edition["slug"]
        with (
            patch.dict("os.environ", {"BUTTONDOWN_AUTO_SEND": "false"}),
            patch("tools.buttondown_draft.request") as provider,
        ):
            result = publish_verified_edition(
                edition, permalink, Path(self.temp.name) / "outbox"
            )
        self.assertEqual(result["status"], "disabled")
        provider.assert_not_called()
