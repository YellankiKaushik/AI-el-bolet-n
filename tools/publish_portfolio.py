"""Export only an exactly authorized Signal Daily portfolio publication job."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile

# Input is UTF-8-only, size-capped, and DTD/entity declarations are rejected before parsing.
import xml.etree.ElementTree as ET  # nosec B405
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation import verify_issue

PUBLICATION_CONFIRMATION = "PUBLISH TO PORTFOLIO"
PORTFOLIO_ORIGIN = "https://kaaush.vercel.app"
CATALOG_FIELDS = {
    "id",
    "version",
    "slug",
    "publishedAt",
    "title",
    "topic",
    "intro",
    "closing",
    "items",
}
STORY_FIELDS = {"headline", "summary", "why", "source", "url", "published_at"}
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def snapshot_sha256(snapshot):
    content = {
        key: snapshot.get(key)
        for key in ("slug", "title", "subject", "intro", "closing", "topic", "items")
    }
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def public_edition(database, issue_id, version, job_id):
    if not isinstance(job_id, str) or not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise ValueError("An explicit publication authorization job is required")
    with closing(
        sqlite3.connect(Path(database).resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        row = conn.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone()
        job = conn.execute("SELECT * FROM publication_jobs WHERE id=?", (job_id,)).fetchone()
        if not row or row["status"] != "published" or row["version"] != version:
            raise ValueError("The exact current published edition version is required")
        if (
            not job
            or job["issue_id"] != issue_id
            or job["published_version"] != version
            or job["authorization_phrase"] != PUBLICATION_CONFIRMATION
        ):
            raise ValueError(
                "This edition has no matching explicit portfolio publication authorization"
            )
        if job["state"] not in ("queued", "running", "waiting", "blocked", "failed", "succeeded"):
            raise ValueError("Publication authorization is not in a recoverable state")
        approval = conn.execute(
            "SELECT id,snapshot_json FROM issue_events WHERE id=? AND issue_id=? AND action='approved'",
            (job["approval_event_id"], issue_id),
        ).fetchone()
        authorized = conn.execute(
            "SELECT 1 FROM issue_events WHERE issue_id=? AND action='publication_authorized' "
            "AND json_extract(snapshot_json,'$.version')=? LIMIT 1",
            (issue_id, version),
        ).fetchone()
        if not approval or not authorized:
            raise ValueError(
                "Matching human approval and publication authorization history is required"
            )
        approved_snapshot = json.loads(approval["snapshot_json"])
        if (
            approved_snapshot.get("version") != job["approved_version"]
            or snapshot_sha256(approved_snapshot) != job["snapshot_sha256"]
        ):
            raise ValueError(
                "The approved human review snapshot does not match the publication job"
            )
        issue = dict(row)
        issue["items"] = json.loads(issue.pop("items_json"))
        if snapshot_sha256(issue) != job["snapshot_sha256"]:
            raise ValueError("Published content differs from the explicitly approved snapshot")
        validated = verify_issue(issue, complete=True)
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", issue["slug"]):
            raise ValueError("Unsafe public slug")
        if not issue["published_at"]:
            raise ValueError("Published editions require a publication timestamp")
        return {
            "id": f"signal-{issue_id}",
            "version": version,
            "slug": issue["slug"],
            "publishedAt": issue["published_at"],
            **{key: validated[key] for key in ("title", "topic", "intro", "closing")},
            "items": [
                {
                    key: item.get(key, "")
                    for key in ("headline", "summary", "why", "source", "url", "published_at")
                }
                for item in validated["items"]
            ],
        }


def _valid_catalog_record(record):
    if not isinstance(record, dict) or set(record) != CATALOG_FIELDS:
        raise ValueError("Portfolio catalog record does not match the public newsletter schema")
    if not isinstance(record["id"], str) or not re.fullmatch(r"signal-[1-9][0-9]*", record["id"]):
        raise ValueError("Portfolio edition ID is invalid")
    if type(record["version"]) is not int or record["version"] < 1:
        raise ValueError("Portfolio edition version is invalid")
    if not isinstance(record["slug"], str) or not re.fullmatch(
        r"[a-z0-9]+(?:-[a-z0-9]+)*", record["slug"]
    ):
        raise ValueError("Portfolio edition slug is invalid")
    try:
        datetime.fromisoformat(record["publishedAt"].replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("Portfolio edition publication date must be ISO formatted") from exc
    for field in ("title", "topic", "intro", "closing"):
        if not isinstance(record[field], str) or not record[field].strip():
            raise ValueError(f"Portfolio edition {field} is required")
    if not isinstance(record["items"], list) or not 1 <= len(record["items"]) <= 6:
        raise ValueError("Portfolio editions must contain one to six stories")
    for item in record["items"]:
        if not isinstance(item, dict) or set(item) != STORY_FIELDS:
            raise ValueError("Portfolio story does not match the public newsletter schema")
        if any(not isinstance(item[key], str) for key in STORY_FIELDS):
            raise ValueError("Portfolio story fields must be strings")
        try:
            source_url = urlsplit(item["url"])
            if (
                source_url.scheme != "https"
                or not source_url.hostname
                or source_url.username
                or source_url.password
            ):
                raise ValueError
        except ValueError as exc:
            raise ValueError("Portfolio story sources must use public HTTPS URLs") from exc
        for field in ("headline", "summary", "why", "source"):
            if not item[field].strip():
                raise ValueError(f"Portfolio story {field} is required")
    return record


def _read_catalog(path, edition):
    records = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    if not isinstance(records, list):
        raise ValueError("Public catalog must be an array")
    ids, slugs = set(), set()
    for record in records:
        _valid_catalog_record(record)
        if record["id"] in ids or record["slug"] in slugs:
            raise ValueError("Existing catalog contains duplicate edition IDs or slugs")
        ids.add(record["id"])
        slugs.add(record["slug"])
    for record in records:
        if record["id"] == edition["id"] or record["slug"] == edition["slug"]:
            if record == edition:
                return records, False
            raise ValueError("Conflicting public edition; existing editions are never overwritten")
    records.append(edition)
    records.sort(key=lambda record: record["publishedAt"], reverse=True)
    return records, True


def _updated_sitemap(path, editions):
    if not path.exists():
        raise ValueError(
            "Portfolio public/sitemap.xml is required for edition permalink publication"
        )
    raw_sitemap = path.read_bytes()
    if len(raw_sitemap) > 2_000_000:
        raise ValueError("Portfolio sitemap.xml exceeds the 2 MB safety limit")
    try:
        decoded_sitemap = raw_sitemap.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Portfolio sitemap.xml must be UTF-8 encoded") from exc
    upper_sitemap = decoded_sitemap.upper()
    if "<!DOCTYPE" in upper_sitemap or "<!ENTITY" in upper_sitemap:
        raise ValueError("Portfolio sitemap.xml may not declare a DTD or entities")
    try:
        # UTF-8, 2 MB cap, and DTD/entity declarations are rejected above.
        root = ET.fromstring(raw_sitemap)  # nosec B314
    except ET.ParseError as exc:
        raise ValueError("Portfolio sitemap.xml is invalid") from exc
    if root.tag != f"{{{SITEMAP_NS}}}urlset":
        raise ValueError("Portfolio sitemap root is not a standard urlset")
    loc_tag = f"{{{SITEMAP_NS}}}loc"
    urls = set()
    for entry in root.findall(f"{{{SITEMAP_NS}}}url"):
        loc = entry.findtext(loc_tag)
        if not loc or loc in urls:
            raise ValueError("Portfolio sitemap has an empty or duplicate URL")
        urls.add(loc)
    archive_url = PORTFOLIO_ORIGIN + "/newsletter"
    if archive_url not in urls:
        raise ValueError("Portfolio newsletter archive URL is missing from the sitemap")
    changed = False
    for record in editions:
        permalink = archive_url + "/" + record["slug"]
        if permalink not in urls:
            item = ET.SubElement(root, f"{{{SITEMAP_NS}}}url")
            ET.SubElement(item, loc_tag).text = permalink
            urls.add(permalink)
            changed = True
    ET.register_namespace("", SITEMAP_NS)
    content = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return content, changed


def _atomic_temp(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    return temporary


def export(database, issue_id, version, job_id, destination):
    edition = public_edition(database, issue_id, version, job_id)
    destination = Path(destination).resolve()
    if destination.suffix != ".json" or destination.resolve() == Path(database).resolve():
        raise ValueError("Choose the portfolio public JSON catalog as destination")
    sitemap = destination.parents[2] / "public" / "sitemap.xml"
    destination.parent.mkdir(parents=True, exist_ok=True)
    lock = destination.with_suffix(".json.lock")
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    catalog_temp = sitemap_temp = None
    try:
        os.close(descriptor)
        records, catalog_changed = _read_catalog(destination, edition)
        sitemap_bytes, sitemap_changed = _updated_sitemap(sitemap, records)
        if catalog_changed:
            catalog_temp = _atomic_temp(
                destination,
                (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            )
        if sitemap_changed:
            sitemap_temp = _atomic_temp(sitemap, sitemap_bytes)
        # Each file replacement is atomic. A retry repairs the sitemap if interrupted between them.
        if catalog_temp:
            os.replace(catalog_temp, destination)
            catalog_temp = None
        if sitemap_temp:
            os.replace(sitemap_temp, sitemap)
            sitemap_temp = None
        return catalog_changed or sitemap_changed
    finally:
        if catalog_temp:
            catalog_temp.unlink(missing_ok=True)
        if sitemap_temp:
            sitemap_temp.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--issue", type=int, required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--job-id", required=True, help="Explicitly authorized publication job")
    parser.add_argument("--output", required=True, help="Portfolio src/data/newsletters.json")
    args = parser.parse_args()
    print(
        "Exported authorized public edition"
        if export(args.database, args.issue, args.version, args.job_id, args.output)
        else "Already exported; no change"
    )
