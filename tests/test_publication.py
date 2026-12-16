import tempfile
import unittest
from pathlib import Path

import db


class PublicationAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.previous = db.DB_PATH
        self.temp = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(self.temp.name) / "publication.db"
        db.init()

    def tearDown(self):
        db.DB_PATH = self.previous
        self.temp.cleanup()

    def create_reviewed_issue(self):
        issue_id = db.create_issue(
            {
                "title": "A verified AI edition",
                "subject": "AI edition",
                "intro": "A source-linked introduction.",
                "closing": "Read the original sources.",
                "topic": "AI",
                "items": [
                    {
                        "headline": "A new open model",
                        "summary": "The source announces a model release.",
                        "why": "Developers can inspect the release notes.",
                        "source": "Example Research",
                        "url": "https://example.org/research/model-release",
                        "published_at": "2026-12-10T10:00:00+00:00",
                    }
                ],
            }
        )
        db.review(issue_id, 1)
        return issue_id

    def test_one_action_approves_and_authorizes_the_exact_reviewed_revision(self):
        issue_id = self.create_reviewed_issue()

        job = db.authorize_portfolio_publication(issue_id, 2, "PUBLISH TO PORTFOLIO")

        issue = db.get_issue(issue_id=issue_id)
        self.assertEqual(issue["status"], "published")
        self.assertEqual(issue["version"], 4)
        self.assertEqual(job["state"], "queued")
        self.assertEqual(job["requested_version"], 2)
        self.assertEqual(job["approved_version"], 3)
        self.assertEqual(job["published_version"], 4)
        self.assertEqual(job["authorization_phrase"], "PUBLISH TO PORTFOLIO")
        self.assertEqual(job["snapshot_sha256"], db.publication_snapshot_sha256(issue))
        with db.connect() as conn:
            approval = conn.execute(
                "SELECT snapshot_json FROM issue_events WHERE id=?",
                (job["approval_event_id"],),
            ).fetchone()
            actions = [
                row[0]
                for row in conn.execute(
                    "SELECT action FROM issue_events WHERE issue_id=? ORDER BY id",
                    (issue_id,),
                )
            ]
        self.assertEqual(
            db.publication_snapshot_sha256(__import__("json").loads(approval[0])),
            job["snapshot_sha256"],
        )
        self.assertEqual(
            actions,
            ["created", "review", "approved", "published", "publication_authorized"],
        )
        with self.assertRaisesRegex(ValueError, "cannot be edited"):
            db.update_issue(issue_id, {**issue, "version": issue["version"]})

        duplicate = db.authorize_portfolio_publication(issue_id, 2, "PUBLISH TO PORTFOLIO")
        self.assertEqual(duplicate["id"], job["id"])
        self.assertEqual(len(db.get_publication_jobs()), 1)

    def test_approved_revision_can_be_authorized_once(self):
        issue_id = self.create_reviewed_issue()
        db.approve(issue_id, 2)

        job = db.authorize_portfolio_publication(issue_id, 3, "PUBLISH TO PORTFOLIO")

        self.assertEqual(job["approved_version"], 3)
        self.assertEqual(job["published_version"], 4)
        self.assertEqual(db.get_issue(issue_id=issue_id)["status"], "published")

    def test_publication_requires_exact_version_and_explicit_confirmation(self):
        issue_id = self.create_reviewed_issue()
        with self.assertRaisesRegex(ValueError, "confirmation"):
            db.authorize_portfolio_publication(issue_id, 2, "")
        with self.assertRaisesRegex(ValueError, "exact edition revision"):
            db.authorize_portfolio_publication(issue_id, 1, "PUBLISH TO PORTFOLIO")
        self.assertEqual(db.get_issue(issue_id=issue_id)["status"], "review")
        self.assertEqual(db.get_publication_jobs(), [])

    def test_approval_that_was_edited_cannot_be_published(self):
        issue_id = self.create_reviewed_issue()
        db.approve(issue_id, 2)
        approved = db.get_issue(issue_id=issue_id)
        db.update_issue(
            issue_id,
            {
                **approved,
                "version": approved["version"],
                "intro": "The content changed after approval.",
            },
        )
        with self.assertRaisesRegex(ValueError, "exact edition revision"):
            db.authorize_portfolio_publication(
                issue_id, approved["version"], "PUBLISH TO PORTFOLIO"
            )
        self.assertEqual(db.get_publication_jobs(), [])


if __name__ == "__main__":
    unittest.main()
