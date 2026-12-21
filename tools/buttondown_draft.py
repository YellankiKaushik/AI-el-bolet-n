"""Private Buttondown adapter for an owner-approved, production-verified digest."""

import json
import hashlib
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import URLError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise URLError("Provider redirects are forbidden")


def draft_payload(edition, origin="https://kaaush.vercel.app"):
    if origin != "https://kaaush.vercel.app" or not re.fullmatch(
        r"[a-z0-9]+(?:-[a-z0-9]+)*", edition["slug"]
    ):
        raise ValueError("Use the verified portfolio origin and public slug")
    # Text is rendered as escaped HTML, never treated as provider instructions.
    from html import escape
    from validation import valid_url

    url = origin + "/newsletter/" + edition["slug"]
    body = f'<p><a href="{url}">Read this edition on the portfolio</a></p><p>{escape(edition["intro"])}</p>'
    for item in edition["items"]:
        source_url = item.get("url", "")
        if not source_url.startswith("https://") or not valid_url(source_url):
            raise ValueError("Subscriber digests require direct HTTPS source links")
        dates = []
        if item.get("published_at"):
            dates.append("Published: " + item["published_at"])
        else:
            dates.append("Publication date not supplied by source")
        if item.get("updated_at") and item["updated_at"] != item.get("published_at"):
            dates.append("Updated: " + item["updated_at"])
        body += (
            f"<h2>{escape(item['headline'])}</h2><p>{escape(item['summary'])}</p>"
            f'<p>{escape(item["why"])}</p><p>Source: <a href="{escape(source_url, quote=True)}">'
            f"{escape(item['source'])}</a> · {escape(' · '.join(dates))}</p>"
        )
    body += f"<p>{escape(edition['closing'])}</p>"
    return {
        "subject": edition["title"],
        "body": body,
        "status": "draft",
        "canonical_url": url,
        "archival_mode": "disabled",
    }


def request(method, path, payload=None):
    token = os.getenv("BUTTONDOWN_API_KEY", "")
    if not token:
        raise ValueError("Connect a private BUTTONDOWN_API_KEY; no request was made")
    req = Request(
        "https://api.buttondown.com/v1/" + path,
        data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": "Token " + token, "Content-Type": "application/json"},
        method=method,
    )
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=30) as response:
        return json.load(response)


def create_draft(edition, ledger):
    """Exclusive durable reservation; ambiguous failures require reconciliation, never retry blindly."""
    from pathlib import Path

    ledger = Path(ledger)
    payload = draft_payload(edition)
    descriptor = os.open(ledger, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "edition_id": edition["id"],
                "version": edition["version"],
                "state": "reserved; reconcile before retry",
            },
            handle,
        )
        handle.flush()
        os.fsync(handle.fileno())
    result = request("POST", "emails", payload)
    if result.get("status") != "draft" or not re.fullmatch(r"[a-zA-Z0-9_-]+", result.get("id", "")):
        raise ValueError("Unexpected provider state; preserve ledger and reconcile")
    with ledger.open("w", encoding="utf-8") as handle:
        json.dump(
            {
                "edition_id": edition["id"],
                "version": edition["version"],
                "provider_id": result["id"],
                "state": "draft",
            },
            handle,
        )
    return result["id"]


def reconcile(provider_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", provider_id):
        raise ValueError("Invalid provider ID")
    return request("GET", "emails/" + provider_id)


def _write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(value, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _accepted_provider_status(status):
    return status in {"about_to_send", "in_flight", "sent"}


def _publish_reserved(ledger, state):
    state["state"] = "publishing"
    _write_json(ledger, state)
    result = request("POST", "emails/" + state["provider_id"] + "/publish")
    if not _accepted_provider_status(result.get("status")):
        raise ValueError(
            "Provider did not confirm that subscriber delivery was queued; reconcile before retrying"
        )
    state["state"] = "queued"
    state["provider_status"] = result["status"]
    state["queued_at"] = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds")
    _write_json(ledger, state)
    return {"status": "queued", "provider_status": result["status"]}


def publish_verified_edition(edition, public_url, ledger_directory):
    """Send one owner-authorized edition per IST day, only after the caller verifies production."""
    if os.getenv("BUTTONDOWN_AUTO_SEND", "false").casefold() != "true":
        return {"status": "disabled"}
    if not os.getenv("BUTTONDOWN_API_KEY"):
        raise ValueError("Buttondown API credentials are missing; no subscriber email was sent")
    expected_url = "https://kaaush.vercel.app/newsletter/" + str(edition.get("slug", ""))
    if public_url != expected_url or not re.fullmatch(
        r"[a-z0-9]+(?:-[a-z0-9]+)*", str(edition.get("slug", ""))
    ):
        raise ValueError(
            "Subscriber delivery requires the exact verified public portfolio permalink"
        )
    if (
        not re.fullmatch(r"signal-[1-9][0-9]*", str(edition.get("id", "")))
        or type(edition.get("version")) is not int
    ):
        raise ValueError("Subscriber delivery requires the exact integer edition revision")

    root = Path(ledger_directory)
    root.mkdir(parents=True, exist_ok=True)
    payload = draft_payload(edition)
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    identity = f"{edition['id']}-r{edition['version']}"
    ledger = root / f"{identity}.json"
    if ledger.exists():
        try:
            state = json.loads(ledger.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError(
                "Existing subscriber-delivery ledger is unreadable; do not retry blindly"
            ) from error
        if state.get("digest") != digest or state.get("public_url") != public_url:
            raise ValueError(
                "Existing subscriber-delivery reservation does not match this exact revision"
            )
        if state.get("state") == "queued":
            return {"status": "queued", "provider_status": state.get("provider_status", "")}
        if state.get("provider_id"):
            remote = reconcile(state["provider_id"])
            remote_status = remote.get("status")
            if _accepted_provider_status(remote_status):
                state["state"] = "queued"
                state["provider_status"] = remote_status
                _write_json(ledger, state)
                return {"status": "queued", "provider_status": remote_status}
            if state.get("state") == "draft" and remote_status == "draft":
                return _publish_reserved(ledger, state)
            state["state"] = "needs_reconciliation"
            state["provider_status"] = str(remote_status or "unknown")[:40]
            _write_json(ledger, state)
            return {"status": "needs_reconciliation"}
        return {"status": "needs_reconciliation"}

    day = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    daily = root / f"daily-{day}.json"
    reservation = {
        "edition_id": edition["id"],
        "version": edition["version"],
        "slug": edition["slug"],
        "public_url": public_url,
        "digest": digest,
        "state": "reserved",
        "reserved_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds"),
    }
    descriptor = os.open(ledger, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(reservation, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        descriptor = os.open(daily, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump({"edition": identity, "state": "reserved"}, handle)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        marker = json.loads(daily.read_text(encoding="utf-8"))
        if marker.get("edition") != identity:
            reservation["state"] = "daily_limit_reached"
            _write_json(ledger, reservation)
            return {"status": "daily_limit_reached"}

    result = request("POST", "emails", payload)
    provider_id = result.get("id", "")
    if result.get("status") != "draft" or not re.fullmatch(r"[a-zA-Z0-9_-]+", provider_id):
        raise ValueError(
            "Unexpected provider draft state; preserve the ledger and reconcile before retry"
        )
    reservation["provider_id"] = provider_id
    reservation["state"] = "draft"
    _write_json(ledger, reservation)
    return _publish_reserved(ledger, reservation)


def send_test(provider_id, reservation):
    """One explicit draft preview to the owner's configured mailbox, never a subscriber send."""
    from validation import email_address

    mailbox = os.getenv("BUTTONDOWN_TEST_EMAIL", "")
    if os.getenv("BUTTONDOWN_TEST_SEND_ENABLED") != "true":
        raise ValueError("Explicitly configure an authorized owner mailbox and enable test sends")
    mailbox = email_address(mailbox)
    if reconcile(provider_id).get("status") != "draft":
        raise ValueError("Test sends require an existing provider draft")
    descriptor = os.open(reservation, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    return request("POST", "emails/" + provider_id + "/send-draft", {"recipients": [mailbox]})
