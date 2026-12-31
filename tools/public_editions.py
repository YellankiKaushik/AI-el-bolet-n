"""Read-only, exact-revision export from the private editor to public JSON files."""

import argparse
import hashlib
import ipaddress
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.publish_portfolio import snapshot_sha256
from tools.release_audit import PATTERNS
from validation import valid_url, verify_issue

ROOT = Path(__file__).resolve().parents[1]
EDITION_DIR = ROOT / "public_content/editions"
CONFIRMATION = "EXPORT PUBLISHED EDITION"
PUBLIC_FIELDS = {"title", "topic", "intro", "closing"}
STORY_FIELDS = {"headline", "summary", "why", "source", "url", "published_at", "updated_at"}
RECORD_FIELDS = PUBLIC_FIELDS | {
    "id",
    "slug",
    "version",
    "approved_version",
    "published_at",
    "status",
    "items",
    "sha256",
}
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SECRET_PATTERNS = PATTERNS + (
    re.compile(rb"\bAIza[\w-]{35}\b"),
    re.compile(rb"\bxox[baprs]-[\w-]{16,}\b"),
    re.compile(rb"\b(?:gh[ousr]_[A-Za-z0-9]{30,}|Bearer\s+[A-Za-z0-9._-]{24,})\b"),
)


def public_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def scan_public(data):
    if any(pattern.search(data) for pattern in SECRET_PATTERNS):
        raise ValueError("Possible credential in public content; review privately")


def digest(record):
    return hashlib.sha256(
        public_bytes({k: v for k, v in record.items() if k != "sha256"})
    ).hexdigest()


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Publication timestamp must include a timezone")
    return dt


def source_date(value):
    if not value:
        return
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("Invalid source date; correct it or leave it unspecified") from exc


def public_url(value):
    if not valid_url(value):
        raise ValueError("Invalid source URL")
    parsed = urlsplit(value)
    host = parsed.hostname.lower()
    if (
        parsed.scheme != "https"
        or "." not in host
        or host.endswith((".local", ".localhost", ".internal"))
    ):
        raise ValueError("Source links must be public HTTPS URLs")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Private source address is forbidden")
    if any(
        re.search(r"(?:token|secret|password|api[_-]?key|signature)", key, re.I)
        for key, _ in parse_qsl(parsed.query)
    ):
        raise ValueError("Source link may contain a private credential")


def validate_record(record):
    if not isinstance(record, dict) or set(record) != RECORD_FIELDS:
        raise ValueError("Unexpected public edition fields")
    if (
        record["status"] != "published"
        or type(record["version"]) is not int
        or type(record["approved_version"]) is not int
        or record["approved_version"] < 1
        or record["version"] != record["approved_version"] + 1
    ):
        raise ValueError("An exact approved and published revision is required")
    if not isinstance(record["id"], str) or not re.fullmatch(r"signal-[1-9][0-9]*", record["id"]):
        raise ValueError("Invalid edition ID")
    if (
        not isinstance(record["slug"], str)
        or len(record["slug"]) > 180
        or not SLUG.fullmatch(record["slug"])
    ):
        raise ValueError("Unsafe edition slug")
    if not isinstance(record["published_at"], str):
        raise ValueError("Publication timestamp is required")
    timestamp(record["published_at"])
    if not isinstance(record["items"], list) or any(
        not isinstance(item, dict) or set(item) != STORY_FIELDS for item in record["items"]
    ):
        raise ValueError("Unexpected public story fields")
    validated = verify_issue({**record, "subject": record["title"]}, complete=True)
    for item, normalized in zip(record["items"], validated["items"], strict=True):
        if item != {key: normalized[key] for key in STORY_FIELDS}:
            raise ValueError("Noncanonical story content")
        public_url(item["url"])
        source_date(item["published_at"])
        source_date(item["updated_at"])
    if any(record[key] != validated[key] for key in PUBLIC_FIELDS):
        raise ValueError("Noncanonical edition content")
    if record["sha256"] != digest(record):
        raise ValueError("Public edition digest mismatch")
    scan_public(public_bytes(record))
    return record


def read_editions(directory):
    directory = Path(directory)
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Public edition directory is required")
    ids, slugs, records = set(), set(), []
    for path in sorted(directory.iterdir()):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected entry in public edition directory")
        if path.name == ".gitkeep" and path.stat().st_size == 0:
            continue
        if path.suffix != ".json" or path.stat().st_size > 150_000:
            raise ValueError("Unexpected or oversized public edition file")
        record = validate_record(json.loads(path.read_text(encoding="utf-8")))
        if path.stem != record["slug"] or record["id"] in ids or record["slug"] in slugs:
            raise ValueError("Duplicate or misnamed public edition")
        ids.add(record["id"])
        slugs.add(record["slug"])
        records.append(record)
    return sorted(
        records, key=lambda r: (timestamp(r["published_at"]), int(r["id"][7:])), reverse=True
    )


def extract(database, issue_id, version):
    """Verify immutable published snapshot against the preceding approval event."""
    if type(issue_id) is not int or type(version) is not int:
        raise ValueError("An exact issue ID and published version are required")
    with closing(
        sqlite3.connect(Path(database).resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    ) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        row = conn.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not row or row["status"] != "published" or row["version"] != version:
            raise ValueError("Only the exact current published edition may be exported")
        current = dict(row)
        current["items"] = json.loads(current.pop("items_json"))
        events = list(
            conn.execute(
                "SELECT action,snapshot_json FROM issue_events WHERE issue_id=? AND action IN ('approved','published') ORDER BY id DESC LIMIT 2",
                (issue_id,),
            )
        )
        if [event["action"] for event in events] != ["published", "approved"]:
            raise ValueError("Matching approval and publication history required")
        published, approved = (json.loads(event["snapshot_json"]) for event in events)
        if (
            published["version"] != version
            or published["status"] != "published"
            or published["published_at"] != current["published_at"]
            or approved["version"] != version - 1
            or approved["status"] != "approved"
            or snapshot_sha256(current) != snapshot_sha256(published)
            or snapshot_sha256(current) != snapshot_sha256(approved)
        ):
            raise ValueError("Published edition differs from approved history")
    validated = verify_issue(current, complete=True)
    record = {
        "id": f"signal-{issue_id}",
        "slug": current["slug"],
        "version": version,
        "approved_version": version - 1,
        "status": "published",
        "published_at": current["published_at"],
        **{key: validated[key] for key in PUBLIC_FIELDS},
        "items": [{key: item[key] for key in STORY_FIELDS} for item in validated["items"]],
    }
    record["sha256"] = digest(record)
    return validate_record(record)


def export(database, issue_id, version, directory, confirmation):
    if confirmation != CONFIRMATION:
        raise ValueError("Explicit public export confirmation required")
    record = extract(database, issue_id, version)
    directory = Path(directory)
    existing = read_editions(directory)
    destination = directory / (record["slug"] + ".json")
    for item in existing:
        if item["id"] == record["id"] or item["slug"] == record["slug"]:
            if item == record:
                return destination, False
            raise ValueError("Conflicting public edition; existing exports are immutable")
    with destination.open("xb") as handle:
        handle.write(public_bytes(record))
    return destination, True


def preview_directory(root, name):
    """Choose a fresh ignored project-site preview without following symlinks."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name):
        raise ValueError("Preview name must be 1–40 letters, numbers, hyphens or underscores")
    workspace = Path(root) / ".tmp"
    parent = workspace / name
    output = parent / "AI-el-bolet-n"
    if workspace.is_symlink() or parent.is_symlink() or output.is_symlink():
        raise ValueError("Preview paths must not be symlinks")
    if parent.exists() and (not parent.is_dir() or any(parent.iterdir())):
        raise ValueError("Choose a fresh preview name; existing files are not overwritten")
    return output


def prepare_review(database, issue_id, version, confirmation, content, output):
    """Export the exact published revision and build a local, verified review artifact."""
    from tools import build_public

    content, output = Path(content), Path(output)
    if output.is_symlink() or (output.exists() and (not output.is_dir() or any(output.iterdir()))):
        raise ValueError("Build output must be a fresh or empty directory")
    # Validate existing settings, catalog, and reader assets before adding a record.
    build_public.render(content)
    path, created = export(database, issue_id, version, content / "editions", confirmation)
    count = build_public.build(output, build_public.render(content))
    # Re-render independently to verify exact bytes against current content.
    build_public.verify(output, build_public.render(content))
    return path, created, count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--issue-id", required=True, type=int)
    parser.add_argument(
        "--version",
        required=True,
        type=int,
        help="Current published revision, after publishing online only locally",
    )
    parser.add_argument("--confirm", required=True)
    parser.add_argument(
        "--preview-name",
        help="Also build and verify an ignored static review preview; choose a fresh name",
    )
    args = parser.parse_args()
    if args.preview_name:
        output = preview_directory(ROOT, args.preview_name)
        path, created, count = prepare_review(
            args.database, args.issue_id, args.version, args.confirm, EDITION_DIR.parent, output
        )
        print(f"Verified {count} public preview files in .tmp/{args.preview_name}/AI-el-bolet-n.")
        print("No Git push, public deployment, or email was performed.")
    else:
        path, created = export(
            args.database, args.issue_id, args.version, EDITION_DIR, args.confirm
        )
    print(
        f"{'Exported' if created else 'Already exported'}: {path.name}. Review the public JSON before committing."
    )


if __name__ == "__main__":
    main()
