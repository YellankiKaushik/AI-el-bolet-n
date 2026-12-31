"""Synthetic approval-to-static-site integration and artifact isolation tests."""

import copy
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import db
from test_production import DatabaseTest, synthetic
from tools import build_public, public_editions


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("href", "src") and value and not value.startswith("#"):
                self.links.append(value)


class StaticReaderTests(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.content = Path(self.temp.name) / "public"
        self.editions = self.content / "editions"
        self.editions.mkdir(parents=True)
        self.configure(False)

    def configure(self, enabled, username=None):
        (self.content / "settings.json").write_text(
            json.dumps({"signup_enabled": enabled, "buttondown_username": username}),
            encoding="utf-8",
        )

    def make_published(self, payload=None):
        identity = db.create_issue(payload or synthetic())
        db.review(identity)
        db.approve(identity)
        db.publish(identity)
        return identity, db.get_issue(issue_id=identity)["version"]

    def publish_export(self, identity, version, confirmation=public_editions.CONFIRMATION):
        return public_editions.export(db.DB_PATH, identity, version, self.editions, confirmation)

    def test_unpublished_and_stale_exports_rejected(self):
        identity = db.create_issue(synthetic())
        for transition in (None, db.review, db.approve):
            if transition:
                transition(identity)
            with self.assertRaisesRegex(ValueError, "published edition"):
                self.publish_export(identity, db.get_issue(issue_id=identity)["version"])
        db.publish(identity)
        version = db.get_issue(issue_id=identity)["version"]
        with self.assertRaises(ValueError):
            self.publish_export(identity, version - 1)
        with self.assertRaisesRegex(ValueError, "confirmation"):
            self.publish_export(identity, version, "wrong")
        self.assertEqual(list(self.editions.iterdir()), [])

    def test_export_checks_approval_history_and_exact_content(self):
        identity, version = self.make_published()
        with db.connect() as conn:
            conn.execute(
                "UPDATE issues SET title='Tampered after approval' WHERE id=?", (identity,)
            )
        with self.assertRaisesRegex(ValueError, "approved history"):
            self.publish_export(identity, version)
        with db.connect() as conn:
            conn.execute(
                "DELETE FROM issue_events WHERE issue_id=? AND action='approved'", (identity,)
            )
        with self.assertRaisesRegex(ValueError, "approval and publication history"):
            self.publish_export(identity, version)

    def test_repeated_export_no_private_data_or_overwrite(self):
        payload = synthetic()
        payload["subject"] = "PRIVATE SUBJECT NOT IN PUBLIC EXPORT"
        payload["items"][0]["source_description"] = "PRIVATE EVIDENCE NOT IN PUBLIC EXPORT"
        identity, version = self.make_published(payload)
        db.create_issue({**synthetic(), "title": "PRIVATE UNAPPROVED DRAFT"})
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO subscribers(email,status,unsubscribe_token,created_at) VALUES(?,?,?,?)",
                ("private-reader@example.org", "active", "private-consent-token", db.now()),
            )
        path, created = self.publish_export(identity, version)
        self.assertTrue(created)
        original = path.read_bytes()
        self.assertEqual(self.publish_export(identity, version), (path, False))
        self.assertEqual(path.read_bytes(), original)
        record = json.loads(original)
        changed = {**record, "intro": "Changed public content"}
        changed["sha256"] = public_editions.digest(changed)
        path.write_bytes(public_editions.public_bytes(changed))
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.publish_export(identity, version)
        path.write_bytes(original)
        artifact = b"\n".join(build_public.render(self.content).values()) + original
        for secret in (
            b"PRIVATE SUBJECT",
            b"PRIVATE EVIDENCE",
            b"PRIVATE UNAPPROVED",
            b"private-reader@example.org",
            b"private-consent-token",
        ):
            self.assertNotIn(secret, artifact)

    def test_invalid_source_missing_content_and_credential_rejected(self):
        for url in (
            "http://example.org/source",
            "https://127.0.0.1/private",
            "https://example.org/?api_key=private",
            "https://user:password@example.org/",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    public_editions.public_url(url)
        identity, version = self.make_published()
        record = public_editions.extract(db.DB_PATH, identity, version)
        for changes in (
            {"intro": ""},
            {"items": []},
            {"status": "draft"},
            {"intro": "ghp_" + "X" * 36},
            {"email": "private@example.org"},
        ):
            broken = {**record, **changes}
            broken["sha256"] = public_editions.digest(broken)
            with self.assertRaises(ValueError):
                public_editions.validate_record(broken)
        broken = copy.deepcopy(record)
        broken["items"][0]["published_at"] = "not a date"
        broken["sha256"] = public_editions.digest(broken)
        with self.assertRaises(ValueError):
            public_editions.validate_record(broken)

    def test_duplicate_id_rejected_even_with_distinct_slug(self):
        identity, version = self.make_published()
        path, _ = self.publish_export(identity, version)
        duplicate = json.loads(path.read_bytes())
        duplicate["slug"] = "other-slug"
        duplicate["sha256"] = public_editions.digest(duplicate)
        (self.editions / "other-slug.json").write_bytes(public_editions.public_bytes(duplicate))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            build_public.render(self.content)

    def test_empty_build_and_disabled_signup(self):
        files = build_public.render(self.content)
        self.assertIn(b"first edition is on its way", files["index.html"])
        self.assertNotIn(b"<item>", files["feed.xml"])
        self.assertEqual(json.loads(files["latest.json"]), {"schema_version": 1, "edition": None})
        self.assertIn(b"noindex,follow", files["404.html"])
        self.assertIn(b"not open yet", files["subscribe/index.html"])
        self.assertNotIn(b"embed-subscribe", files["subscribe/index.html"])
        self.assertFalse(any(name.startswith("issue/") for name in files))
        self.assertTrue(
            all(
                name.endswith((".html", ".css", ".js", ".xml", ".txt", ".woff2"))
                or name in (".nojekyll", "latest.json")
                for name in files
            )
        )
        self.assertNotIn("assets/app.js", files)
        self.assertNotIn("assets/style.css", files)
        self.assertNotIn("assets/subscribe.js", files)
        self.assertIn("assets/icons-LICENSE.txt", files)
        self.assertIn(b'<svg aria-hidden="true"', files["index.html"])
        for asset in build_public.reader_ui.FONT_ASSETS:
            self.assertIn("assets/" + asset, files)
        for name in (
            "index.html",
            "archive/index.html",
            "subscribe/index.html",
            "privacy/index.html",
            "404.html",
        ):
            with self.subTest(page=name):
                self.assertIn(b"Kaushik Yellanki", files[name])
                self.assertIn(b'aria-label="Dark mode"', files[name])
                self.assertIn(b"https://kaaush.vercel.app/", files[name])

    def test_provider_form_is_opt_in_and_validated(self):
        self.configure(True, "synthetic-owner-test")
        content = build_public.render(self.content)["subscribe/index.html"]
        self.assertIn(
            b"https://buttondown.com/api/emails/embed-subscribe/synthetic-owner-test", content
        )
        self.assertIn(b'method="post"', content)
        self.assertIn(b'type="email"', content)
        self.assertIn(b"Confirm the link", content)
        self.assertNotIn(b"api_key", content)
        for username in (None, "../admin", 'evil" onclick="bad'):
            with self.subTest(username=username):
                self.configure(True, username)
                with self.assertRaises(ValueError):
                    build_public.render(self.content)

    def test_sorted_reproducible_site_and_all_project_links(self):
        for title in ("First & older", "Second <newer>"):
            identity, version = self.make_published({**synthetic(), "title": title})
            self.publish_export(identity, version)
        records = public_editions.read_editions(self.editions)
        self.assertEqual(records[0]["title"], "Second <newer>")
        files = build_public.render(self.content)
        self.assertEqual(files, build_public.render(self.content))
        summary = json.loads(files["latest.json"])
        self.assertEqual(
            summary,
            {
                "schema_version": 1,
                "edition": {
                    key: records[0][key]
                    for key in ("title", "topic", "intro", "published_at", "slug")
                },
            },
        )
        self.assertLess(
            files["feed.xml"].index(b"Second &lt;newer&gt;"),
            files["feed.xml"].index(b"First &amp; older"),
        )
        self.assertIn(b"&lt;newer&gt;", files["archive/index.html"])
        for name, content in files.items():
            if not name.endswith(".html"):
                continue
            parser = Links()
            parser.feed(content.decode())
            for link in parser.links:
                target = urlsplit(link)
                if target.netloc and target.netloc != "yellankikaushik.github.io":
                    continue
                self.assertTrue(target.path.startswith(build_public.BASE), link)
                relative = target.path[len(build_public.BASE) :]
                if not relative or relative.endswith("/"):
                    relative += "index.html"
                self.assertIn(relative, files, link)
        one, two = Path(self.temp.name) / "one", Path(self.temp.name) / "two"
        self.assertEqual(build_public.build(one, files), build_public.build(two, files))
        for name in files:
            self.assertEqual((one / name).read_bytes(), (two / name).read_bytes())
        with self.assertRaises(ValueError):
            build_public.build(one, files)

    def test_prepare_review_rejects_unapproved_and_builds_only_exact_public_record(self):
        identity = db.create_issue(synthetic())
        output = Path(self.temp.name) / "preview" / "AI-el-bolet-n"
        with self.assertRaisesRegex(ValueError, "published edition"):
            public_editions.prepare_review(
                db.DB_PATH,
                identity,
                db.get_issue(issue_id=identity)["version"],
                public_editions.CONFIRMATION,
                self.content,
                output,
            )
        self.assertFalse(output.exists())
        self.assertEqual(list(self.editions.iterdir()), [])
        db.review(identity)
        db.approve(identity)
        db.publish(identity)
        version = db.get_issue(issue_id=identity)["version"]
        path, created, count = public_editions.prepare_review(
            db.DB_PATH, identity, version, public_editions.CONFIRMATION, self.content, output
        )
        self.assertTrue(created)
        self.assertTrue(path.is_file())
        self.assertEqual(count, build_public.verify(output, build_public.render(self.content)))
        with self.assertRaisesRegex(ValueError, "fresh or empty"):
            public_editions.prepare_review(
                db.DB_PATH, identity, version, public_editions.CONFIRMATION, self.content, output
            )
        retry = Path(self.temp.name) / "retry"
        self.assertEqual(
            public_editions.prepare_review(
                db.DB_PATH, identity, version, public_editions.CONFIRMATION, self.content, retry
            ),
            (path, False, count),
        )

    def test_preview_directory_stays_ignored_and_does_not_overwrite(self):
        root = Path(self.temp.name)
        for name in ("../data", "folder/other", "", "." * 45):
            with self.subTest(name=name), self.assertRaises(ValueError):
                public_editions.preview_directory(root, name)
        output = public_editions.preview_directory(root, "issue-42-v4")
        self.assertEqual(output, root / ".tmp" / "issue-42-v4" / "AI-el-bolet-n")
        output.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "fresh preview name"):
            public_editions.preview_directory(root, "issue-42-v4")

    def test_artifact_verification_rejects_extra_missing_and_modified_files(self):
        files = build_public.render(self.content)
        output = Path(self.temp.name) / "site"
        build_public.build(output, files)
        private = output / "private.db"
        private.write_bytes(b"private fixture")
        with self.assertRaises(ValueError):
            build_public.verify(output, files)
        private.unlink()
        (output / "private").mkdir()
        with self.assertRaises(ValueError):
            build_public.verify(output, files)
        (output / "private").rmdir()
        (output / "index.html").write_text("tampered", encoding="utf-8")
        with self.assertRaises(ValueError):
            build_public.verify(output, files)
        (output / "index.html").unlink()
        with self.assertRaises(ValueError):
            build_public.verify(output, files)

    def test_content_root_rejects_private_or_unexpected_inputs(self):
        (self.editions / "private.db").write_bytes(b"never copy this")
        with self.assertRaises(ValueError):
            build_public.render(self.content)
        (self.editions / "private.db").unlink()
        (self.content / ".env").write_text("PRIVATE=fixture", encoding="utf-8")
        with self.assertRaises(ValueError):
            build_public.render(self.content)
