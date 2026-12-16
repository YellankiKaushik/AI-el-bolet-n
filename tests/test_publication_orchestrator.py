import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import db
from tools.publish_portfolio import public_edition
from tools import publication_orchestrator


class PublicationOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous_db = db.DB_PATH
        self.root = Path(self.temp.name)
        db.DB_PATH = self.root / "private" / "signal_daily.db"
        db.init()

    def tearDown(self):
        db.DB_PATH = self.previous_db
        self.temp.cleanup()

    def authorize_fixture(self):
        issue_id = db.create_issue(
            {
                "title": "Synthetic publication test",
                "subject": "Fixture only",
                "intro": "Synthetic isolated publication content.",
                "closing": "Fixture ends here.",
                "topic": "Research",
                "items": [
                    {
                        "headline": "A fictional open research release",
                        "summary": "This story is a test fixture, not a real announcement.",
                        "why": "It checks that the export boundary keeps public fields only.",
                        "source": "Synthetic test source",
                        "url": "https://example.org/fixture/release",
                        "published_at": "2026-12-10T12:00:00+00:00",
                    }
                ],
            }
        )
        db.review(issue_id, 1)
        return db.authorize_portfolio_publication(issue_id, 2, "PUBLISH TO PORTFOLIO")

    @staticmethod
    def git(path, *args):
        result = subprocess.run(
            ["git", *args],
            cwd=path,
            env={
                key: value for key, value in os.environ.items() if not key.startswith("GIT_CONFIG_")
            },
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise AssertionError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def make_portfolio(self):
        portfolio = self.root / "temporary-portfolio"
        (portfolio / "src" / "data").mkdir(parents=True)
        (portfolio / "public").mkdir()
        catalog = [
            {
                "id": "signal-999",
                "version": 4,
                "slug": "previous-public-edition",
                "publishedAt": "2026-12-09T12:00:00+00:00",
                "title": "Previous approved edition",
                "topic": "AI",
                "intro": "An existing public catalog entry.",
                "closing": "Previous close.",
                "items": [
                    {
                        "headline": "Previous story",
                        "summary": "Already public.",
                        "why": "Preservation test.",
                        "source": "Example",
                        "url": "https://example.org/previous",
                        "published_at": "2026-12-09",
                    }
                ],
            }
        ]
        (portfolio / "src" / "data" / "newsletters.json").write_text(
            json.dumps(catalog, indent=2) + "\n", encoding="utf-8"
        )
        (portfolio / "public" / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            "<url><loc>https://kaaush.vercel.app/</loc></url>"
            "<url><loc>https://kaaush.vercel.app/newsletter</loc></url>"
            "<url><loc>https://kaaush.vercel.app/newsletter/previous-public-edition</loc></url>"
            "</urlset>",
            encoding="utf-8",
        )
        self.git(portfolio, "init")
        self.git(portfolio, "checkout", "-b", "main")
        self.git(portfolio, "config", "user.name", "Signal Daily Test")
        self.git(portfolio, "config", "user.email", "signal-daily-test@example.org")
        self.git(portfolio, "add", "--", ".")
        self.git(portfolio, "commit", "-m", "Create isolated portfolio fixture")
        self.git(portfolio, "checkout", "-b", "signal-daily/issue-1-v3")
        return portfolio

    def test_stage_commit_limits_file_group_and_preserves_previous_editions(self):
        job = self.authorize_fixture()
        portfolio = self.make_portfolio()

        sha, edition, changed = publication_orchestrator._stage_and_commit(job, portfolio)

        self.assertTrue(changed)
        self.assertEqual(len(sha), 40)
        self.assertEqual(edition["id"], f"signal-{job['issue_id']}")
        changed_paths = set(
            self.git(portfolio, "show", "--pretty=", "--name-only", "HEAD").splitlines()
        )
        self.assertEqual(changed_paths, {"src/data/newsletters.json", "public/sitemap.xml"})
        records = json.loads(
            (portfolio / "src" / "data" / "newsletters.json").read_text(encoding="utf-8")
        )
        self.assertEqual({record["id"] for record in records}, {"signal-999", edition["id"]})
        sitemap = (portfolio / "public" / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("/newsletter/previous-public-edition", sitemap)
        self.assertIn(f"/newsletter/{edition['slug']}", sitemap)

        repeated_sha, repeated_edition, repeated_change = (
            publication_orchestrator._stage_and_commit(job, portfolio)
        )
        self.assertEqual(repeated_sha, sha)
        self.assertEqual(repeated_edition, edition)
        self.assertFalse(repeated_change)

    def test_blocked_pull_request_is_recoverable_without_automatic_merge(self):
        job = self.authorize_fixture()
        head_sha = "a" * 40
        pr = {
            "number": 12,
            "url": "https://github.com/YellankiKaushik/KAUSHIK/pull/12",
            "state": "OPEN",
        }
        with (
            patch.object(publication_orchestrator, "_find_pull_request", return_value=None),
            patch.object(
                publication_orchestrator, "_prepare_worktree", return_value=(self.root, self.root)
            ),
            patch.object(
                publication_orchestrator, "_stage_and_commit", return_value=(head_sha, {}, True)
            ),
            patch.object(publication_orchestrator, "_portfolio_checks"),
            patch.object(publication_orchestrator, "_create_or_reuse_pr", return_value=pr),
            patch.object(
                publication_orchestrator,
                "_merge_pull_request",
                side_effect=publication_orchestrator.ReleaseBlocked(
                    "Repository review is required."
                ),
            ),
            patch("tools.daily_agent.notify_windows") as notify,
        ):
            self.assertFalse(publication_orchestrator.run_job(job["id"]))
        blocked = db.get_publication_job(job["id"])
        self.assertEqual(blocked["state"], "blocked")
        self.assertEqual(blocked["pr_number"], 12)
        self.assertIn("Repository review is required", blocked["error"])
        notify.assert_called_once_with("PublicationFailed")

        self.assertTrue(db.retry_publication_job(job["id"]))
        with (
            patch.object(
                publication_orchestrator,
                "_find_pull_request",
                return_value={**pr, "state": "MERGED", "mergeCommit": {"oid": head_sha}},
            ),
            patch.object(publication_orchestrator, "_portfolio_root", return_value=self.root),
            patch.object(
                publication_orchestrator,
                "_wait_for_deployment",
                return_value=({}, {}, "https://kaaush.vercel.app"),
            ),
            patch.object(
                publication_orchestrator,
                "_verify_vercel_routes",
                return_value=({}, "https://kaaush.vercel.app/newsletter/synthetic"),
            ),
            patch("tools.daily_agent.notify_windows") as notify,
        ):
            self.assertTrue(publication_orchestrator.run_job(job["id"]))
        succeeded = db.get_publication_job(job["id"])
        self.assertEqual(succeeded["state"], "succeeded")
        self.assertEqual(succeeded["merge_commit_sha"], head_sha)
        self.assertEqual(succeeded["public_url"], "https://kaaush.vercel.app/newsletter/synthetic")
        notify.assert_called_once_with("EditionPublished")
        self.assertFalse(db.retry_publication_job(job["id"]))

    def test_authorized_fixture_runs_through_preview_and_production_verification(self):
        job = self.authorize_fixture()
        portfolio = self.make_portfolio()
        head_sha = "c" * 40
        merge_sha = "d" * 40
        edition = public_edition(db.DB_PATH, job["issue_id"], job["published_version"], job["id"])
        open_pr = {
            "number": 18,
            "url": "https://github.com/YellankiKaushik/KAUSHIK/pull/18",
            "state": "OPEN",
        }
        merged_pr = {**open_pr, "state": "MERGED", "mergeCommit": {"oid": merge_sha}}

        def response(url, _worktree):
            if url.endswith("/sitemap.xml"):
                return f"<urlset><loc>https://kaaush.vercel.app/newsletter/{edition['slug']}</loc></urlset>"
            return "synthetic deployment response"

        with (
            patch.object(
                publication_orchestrator, "_find_pull_request", side_effect=[None, merged_pr]
            ),
            patch.object(
                publication_orchestrator, "_prepare_worktree", return_value=(portfolio, portfolio)
            ),
            patch.object(publication_orchestrator, "_portfolio_checks"),
            patch.object(publication_orchestrator, "_create_or_reuse_pr", return_value=open_pr),
            patch.object(publication_orchestrator, "_wait_for_checks"),
            patch.object(
                publication_orchestrator,
                "_wait_for_deployment",
                side_effect=[
                    ({}, {}, "https://preview.example.invalid"),
                    ({}, {}, "https://kaaush.vercel.app"),
                ],
            ),
            patch.object(
                publication_orchestrator, "_json_command", return_value={"headRefOid": head_sha}
            ),
            patch.object(
                publication_orchestrator, "_gh", return_value=SimpleNamespace(returncode=0)
            ),
            patch.object(publication_orchestrator, "_vercel_curl", side_effect=response),
            patch("tools.daily_agent.notify_windows") as notify,
        ):
            self.assertTrue(publication_orchestrator.run_job(job["id"]))

        result = db.get_publication_job(job["id"])
        self.assertEqual(result["state"], "succeeded")
        self.assertEqual(result["source_commit_sha"], self.git(portfolio, "rev-parse", "HEAD"))
        self.assertEqual(result["merge_commit_sha"], merge_sha)
        self.assertEqual(result["deployment_status"], "production_verified")
        self.assertEqual(
            result["public_url"],
            f"https://kaaush.vercel.app/newsletter/{edition['slug']}",
        )
        catalog = json.loads(
            (portfolio / "src" / "data" / "newsletters.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(catalog), 2)
        self.assertFalse(publication_orchestrator.run_job(job["id"]))
        notify.assert_called_once_with("EditionPublished")


if __name__ == "__main__":
    unittest.main()
