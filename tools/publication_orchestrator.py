"""Run an explicitly authorized edition through the normal portfolio release gates."""

import json
import logging
import os
import re
import shutil
import subprocess  # nosec B404
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "YellankiKaushik/KAUSHIK"
LOGGER = logging.getLogger(__name__)
EXPECTED_REMOTE = "https://github.com/YellankiKaushik/KAUSHIK.git"
PRODUCTION_ORIGIN = "https://kaaush.vercel.app"
POLL_SECONDS = 20
CHECK_TIMEOUT_SECONDS = 45 * 60
DEPLOYMENT_TIMEOUT_SECONDS = 20 * 60
WORKERS = {}
WORKER_LOCK = threading.Lock()
RECOVERY_THREAD = None


class ReleaseBlocked(RuntimeError):
    """A human or external release gate needs attention; never bypass it."""


def _run(args, *, cwd=None, timeout=120, env=None, check=True):
    child_env = os.environ.copy()
    child_env.update({"GH_PROMPT_DISABLED": "1", "CI": "1"})
    if env:
        child_env.update(env)
    try:
        # Fixed argument arrays and shell=False prevent command-string interpretation.
        result = subprocess.run(  # nosec B603
            [str(arg) for arg in args],
            cwd=cwd,
            env=child_env,
            text=True,
            encoding="utf-8",
            errors="replace",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ReleaseBlocked(
            f"{Path(str(args[0])).name} did not complete; verify its local installation and authorization."
        ) from exc
    if check and result.returncode:
        raise RuntimeError(
            f"{Path(str(args[0])).name} exited with status {result.returncode}; the release stopped safely."
        )
    return result


def _json_command(args, *, cwd=None, timeout=60):
    result = _run(args, cwd=cwd, timeout=timeout)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "A release service returned invalid JSON; no further release action was taken."
        ) from exc


def _git(root, *args, timeout=120, check=True):
    return _run(["git", *args], cwd=root, timeout=timeout, check=check)


def _gh(*args, timeout=120, check=True):
    return _run(["gh", *args], timeout=timeout, check=check)


def _portfolio_root():
    configured = os.getenv("PORTFOLIO_REPOSITORY", "").strip()
    candidate = Path(configured).expanduser() if configured else ROOT.parent / "portfolio"
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise ReleaseBlocked("The configured KAUSHIK portfolio checkout is missing.")
    remote = _git(candidate, "remote", "get-url", "origin").stdout.strip().rstrip("/")
    if remote not in (
        EXPECTED_REMOTE,
        EXPECTED_REMOTE.removesuffix(".git"),
        "git@github.com:YellankiKaushik/KAUSHIK.git",
    ):
        raise ReleaseBlocked(
            "The configured portfolio checkout does not point to YellankiKaushik/KAUSHIK."
        )
    return candidate


def _worktree_path(job_id):
    import db

    base = Path(db.DB_PATH).resolve().parent / "publication-work"
    path = (base / job_id).resolve()
    if base.resolve() not in path.parents:
        raise ReleaseBlocked("The private publication worktree path is invalid.")
    return base, path


def _prepare_worktree(job):
    root = _portfolio_root()
    _run(["gh", "auth", "status", "--hostname", "github.com"], cwd=root, timeout=20)
    if not shutil.which("git") or not shutil.which("gh"):
        raise ReleaseBlocked(
            "Git and GitHub CLI are required for the authorized portfolio release."
        )
    _git(root, "fetch", "origin", "main", "--quiet", timeout=180)
    base, worktree = _worktree_path(job["id"])
    base.mkdir(parents=True, exist_ok=True)
    branch = job["branch_name"]
    if not re.fullmatch(r"signal-daily/issue-[1-9][0-9]*-v[1-9][0-9]*", branch):
        raise ReleaseBlocked("Publication job branch identity is invalid.")
    if not worktree.exists():
        remote_ref = _git(
            root, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}", check=False
        )
        local_ref = _git(
            root, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False
        )
        if remote_ref.returncode == 0:
            _git(
                root,
                "worktree",
                "add",
                "--track",
                "-b",
                branch,
                str(worktree),
                f"origin/{branch}",
                timeout=180,
            )
        elif local_ref.returncode == 0:
            _git(root, "worktree", "add", str(worktree), branch, timeout=180)
        else:
            _git(root, "worktree", "add", "-b", branch, str(worktree), "origin/main", timeout=180)
    if not (worktree / ".git").exists():
        raise ReleaseBlocked("The saved publication worktree is not a valid Git worktree.")
    actual_branch = _git(worktree, "branch", "--show-current").stdout.strip()
    if actual_branch != branch:
        raise ReleaseBlocked("The saved publication worktree is on an unexpected branch.")
    if _git(worktree, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise ReleaseBlocked(
            "The saved publication worktree contains edits outside a safe retry; inspect it before continuing."
        )
    _git(worktree, "fetch", "origin", "main", "--quiet", timeout=180)
    ancestor = _git(worktree, "merge-base", "--is-ancestor", "origin/main", "HEAD", check=False)
    if ancestor.returncode:
        # An authorized content branch may be behind main. Merge only the latest main; conflicts stop safely.
        result = _git(worktree, "merge", "--no-edit", "origin/main", timeout=180, check=False)
        if result.returncode:
            _git(worktree, "merge", "--abort", check=False)
            raise ReleaseBlocked(
                "Portfolio main advanced with a content conflict; the publication branch needs review."
            )
    return root, worktree


def _portfolio_checks(worktree):
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    node = shutil.which("node.exe") or shutil.which("node")
    if not npm or not node:
        raise ReleaseBlocked("Node.js and npm are required for portfolio checks.")
    env = {
        "npm_config_audit": "false",
        "npm_config_fund": "false",
        "VERCEL_TELEMETRY_DISABLED": "1",
    }
    _run([npm, "ci", "--no-audit", "--no-fund"], cwd=worktree, timeout=900, env=env)
    checks = [
        ([npm, "run", "build"], env),
        ([npm, "run", "build", "--", "--outDir", "dist-vercel.local"], {**env, "VERCEL": "1"}),
        ([npm, "exec", "--no-install", "--", "tsc", "--noEmit", "-p", "tsconfig.app.json"], env),
        ([npm, "exec", "--no-install", "--", "tsc", "--noEmit", "-p", "tsconfig.node.json"], env),
        ([npm, "exec", "--no-install", "--", "eslint", "."], env),
        (
            [
                node,
                "--test",
                *sorted(str(path) for path in (worktree / "tests").glob("*.test.mjs")),
            ],
            env,
        ),
        ([npm, "audit", "--omit=dev", "--audit-level=high"], {**env, "npm_config_audit": "true"}),
        ([npm, "audit", "--audit-level=high"], {**env, "npm_config_audit": "true"}),
    ]
    for command, command_env in checks:
        _run(command, cwd=worktree, timeout=1200, env=command_env)


def _stage_and_commit(job, worktree):
    import db
    from tools.publish_portfolio import export, public_edition

    edition = public_edition(
        db.DB_PATH,
        job["issue_id"],
        job["published_version"],
        job["id"],
    )
    changed = export(
        db.DB_PATH,
        job["issue_id"],
        job["published_version"],
        job["id"],
        worktree / "src" / "data" / "newsletters.json",
    )
    allowed = {"src/data/newsletters.json", "public/sitemap.xml"}
    changes = {
        line[3:].replace("\\", "/")
        for line in _git(
            worktree, "status", "--porcelain", "--untracked-files=no"
        ).stdout.splitlines()
    }
    if changes - allowed:
        raise ReleaseBlocked("Only the newsletter catalog and sitemap may be part of this release.")
    if changes:
        _git(worktree, "add", "--", *sorted(changes))
        staged = {
            line.replace("\\", "/")
            for line in _git(worktree, "diff", "--cached", "--name-only").stdout.splitlines()
        }
        if staged != changes or staged - allowed:
            raise ReleaseBlocked("Staged portfolio paths changed unexpectedly; nothing was pushed.")
        _git(worktree, "diff", "--cached", "--check")
        _git(
            worktree,
            "commit",
            "-m",
            f"Publish Signal Daily issue {job['issue_id']} revision {job['approved_version']}",
            timeout=180,
        )
    sha = _git(worktree, "rev-parse", "HEAD").stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("The portfolio publication commit SHA is invalid.")
    return sha, edition, bool(changes) or changed


def _find_pull_request(branch):
    records = _json_command(
        [
            "gh",
            "pr",
            "list",
            "--repo",
            REPOSITORY,
            "--head",
            f"YellankiKaushik:{branch}",
            "--state",
            "all",
            "--json",
            "number,url,state,headRefName,baseRefName,mergeCommit",
        ]
    )
    matches = [
        item for item in records if item["headRefName"] == branch and item["baseRefName"] == "main"
    ]
    if len(matches) > 1:
        raise ReleaseBlocked(
            "More than one portfolio release pull request matches this publication job."
        )
    return matches[0] if matches else None


def _create_or_reuse_pr(job, head_sha, worktree):
    import db

    pr = _find_pull_request(job["branch_name"])
    if pr and pr["state"] == "MERGED":
        return pr
    if pr and pr["state"] == "CLOSED":
        raise ReleaseBlocked("The existing publication pull request was closed without merging.")
    pushed = _git(
        worktree, "push", "--set-upstream", "origin", job["branch_name"], timeout=300, check=False
    )
    if pushed.returncode:
        # A dropped response can leave the remote branch updated. Inspect it before retrying.
        _git(worktree, "fetch", "origin", job["branch_name"], timeout=180, check=False)
        remote_sha = _git(
            worktree, "rev-parse", f"origin/{job['branch_name']}", check=False
        ).stdout.strip()
        local_sha = _git(worktree, "rev-parse", "HEAD").stdout.strip()
        if remote_sha != local_sha:
            raise ReleaseBlocked(
                "GitHub did not confirm the publication branch push; verify remote state before retrying."
            )
    db.update_publication_job(job["id"], source_commit_sha=head_sha, stage="branch_pushed")
    if pr:
        return pr
    body = (
        f"## Authorized Signal Daily publication\n\n"
        f"This change exports issue `{job['issue_id']}` revision `{job['approved_version']}` after explicit owner authorization.\n\n"
        "Scope is limited to `src/data/newsletters.json` and `public/sitemap.xml`. "
        "The normal newsletter checks and Vercel preview must pass before a normal merge."
    )
    body_path = Path(db.DB_PATH).resolve().parent / f"publication-{job['id']}-pr.md"
    body_path.write_text(body, encoding="utf-8")
    try:
        _gh(
            "pr",
            "create",
            "--repo",
            REPOSITORY,
            "--base",
            "main",
            "--head",
            job["branch_name"],
            "--title",
            f"Publish Signal Daily issue {job['issue_id']} revision {job['approved_version']}",
            "--body-file",
            str(body_path),
            timeout=120,
            check=False,
        )
    finally:
        body_path.unlink(missing_ok=True)
    pr = _find_pull_request(job["branch_name"])
    if not pr:
        raise ReleaseBlocked(
            "GitHub did not create or report the publication pull request; verify repository permissions."
        )
    db.update_publication_job(
        job["id"], pr_number=pr["number"], pr_url=pr["url"], stage="pull_request_open"
    )
    return pr


def _checks_for_sha(sha):
    checks = _json_command(["gh", "api", f"repos/{REPOSITORY}/commits/{sha}/check-runs"])
    statuses = _json_command(["gh", "api", f"repos/{REPOSITORY}/commits/{sha}/status"])
    runs = checks.get("check_runs", [])
    if any(
        item.get("conclusion")
        in ("failure", "timed_out", "cancelled", "action_required", "startup_failure")
        for item in runs
    ):
        return "failed"
    if any(item.get("state") not in ("success",) for item in statuses.get("statuses", [])):
        if any(
            item.get("state") == "failure" or item.get("state") == "error"
            for item in statuses.get("statuses", [])
        ):
            return "failed"
        return "pending"
    if not runs or any(
        item.get("status") != "completed"
        or item.get("conclusion") not in ("success", "neutral", "skipped")
        for item in runs
    ):
        return "pending"
    workflows = _json_command(
        [
            "gh",
            "run",
            "list",
            "--repo",
            REPOSITORY,
            "--commit",
            sha,
            "--json",
            "status,conclusion,workflowName,url",
        ]
    )
    newsletter_runs = [
        run for run in workflows if run.get("workflowName") == "Newsletter integration checks"
    ]
    if not newsletter_runs:
        return "pending"
    if not any(
        run.get("status") == "completed" and run.get("conclusion") == "success"
        for run in newsletter_runs
    ):
        if any(
            run.get("status") == "completed" and run.get("conclusion") not in ("success",)
            for run in newsletter_runs
        ):
            return "failed"
        return "pending"
    return "success"


def _deployment_for_sha(sha, environment):
    records = _json_command(["gh", "api", f"repos/{REPOSITORY}/deployments?sha={sha}&per_page=30"])
    candidates = [
        record
        for record in records
        if record.get("sha") == sha and record.get("environment", "").lower() == environment.lower()
    ]
    for deployment in candidates:
        statuses = _json_command(
            ["gh", "api", f"repos/{REPOSITORY}/deployments/{deployment['id']}/statuses?per_page=1"]
        )
        if statuses:
            status = statuses[0]
            if status.get("state") == "failure" or status.get("state") == "error":
                raise ReleaseBlocked(
                    f"The Vercel {environment.lower()} deployment failed for commit {sha}."
                )
            url = status.get("environment_url") or status.get("target_url")
            if status.get("state") == "success" and url:
                parsed = urlsplit(url)
                if (
                    parsed.scheme == "https"
                    and parsed.hostname
                    and (
                        parsed.hostname.endswith(".vercel.app")
                        or parsed.hostname == "kaaush.vercel.app"
                    )
                ):
                    return deployment, status, url.rstrip("/")
    return None


def _wait_for_checks(job, sha):
    import db

    deadline = time.monotonic() + CHECK_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        db.update_publication_job(job["id"], stage="github_checks")
        state = _checks_for_sha(sha)
        if state == "success":
            return
        if state == "failed":
            raise ReleaseBlocked(
                "Portfolio GitHub checks failed. Open the linked pull request to inspect the exact failing check."
            )
        time.sleep(POLL_SECONDS)
    raise ReleaseBlocked(
        "Portfolio GitHub checks did not finish within 45 minutes; the pull request remains open."
    )


def _wait_for_deployment(job, sha, environment):
    import db

    deadline = time.monotonic() + DEPLOYMENT_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        db.update_publication_job(job["id"], stage=f"verifying_{environment.lower()}_deployment")
        deployment = _deployment_for_sha(sha, environment)
        if deployment:
            return deployment
        time.sleep(POLL_SECONDS)
    raise ReleaseBlocked(
        f"Vercel has not reported a successful {environment.lower()} deployment for exact commit {sha}."
    )


def _vercel_command():
    executable = shutil.which("vercel.cmd") or shutil.which("vercel")
    if executable:
        return [executable]
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise ReleaseBlocked(
            "Vercel CLI could not be found; the protected preview was not inspected."
        )
    return [npm, "exec", "--yes", "--package=vercel@54.4.1", "--", "vercel"]


def _vercel_curl(url, worktree):
    command = _vercel_command() + [
        "curl",
        "--url",
        url,
        "--fail",
        "--silent",
        "--show-error",
        "--max-time",
        "40",
    ]
    result = _run(command, cwd=worktree, timeout=55, check=False)
    if result.returncode:
        raise ReleaseBlocked(
            "Protected Vercel preview could not be read through the existing Vercel CLI authentication. Verify Vercel CLI access; deployment protection remains enabled."
        )
    return result.stdout


def _verify_vercel_routes(job, worktree, deployment_url, production=False):
    import db

    from tools.publish_portfolio import public_edition

    issue = db.get_issue(issue_id=job["issue_id"])
    edition = public_edition(db.DB_PATH, job["issue_id"], job["published_version"], job["id"])
    base = PRODUCTION_ORIGIN if production else deployment_url
    routes = ["/", "/newsletter", "/sitemap.xml", f"/newsletter/{edition['slug']}"]
    responses = {}
    for route in routes:
        content = _vercel_curl(base + route, worktree)
        if not content:
            raise ReleaseBlocked(
                f"The verified Vercel deployment returned an empty response for {route}."
            )
        responses[route] = content
    sitemap = responses["/sitemap.xml"]
    if f"{PRODUCTION_ORIGIN}/newsletter/{edition['slug']}" not in sitemap:
        raise ReleaseBlocked(
            "The deployed sitemap does not include the authorized edition permalink."
        )
    if production and issue["status"] != "published":
        raise ReleaseBlocked(
            "The authorized local edition is no longer published in the private database."
        )
    return edition, PRODUCTION_ORIGIN + "/newsletter/" + edition["slug"]


def _merge_pull_request(job, pr, worktree=None):
    import db

    if pr["state"] == "MERGED":
        commit = (pr.get("mergeCommit") or {}).get("oid")
        if not commit:
            details = _json_command(
                [
                    "gh",
                    "pr",
                    "view",
                    str(pr["number"]),
                    "--repo",
                    REPOSITORY,
                    "--json",
                    "mergeCommit,state",
                ]
            )
            commit = (details.get("mergeCommit") or {}).get("oid")
        if not commit:
            raise ReleaseBlocked("The merged publication pull request has no recorded merge SHA.")
        db.update_publication_job(
            job["id"],
            pr_number=pr["number"],
            pr_url=pr["url"],
            merge_commit_sha=commit,
            stage="merged",
        )
        return commit
    if pr["state"] != "OPEN":
        raise ReleaseBlocked("The portfolio publication pull request is not open.")
    head_sha = _json_command(
        ["gh", "pr", "view", str(pr["number"]), "--repo", REPOSITORY, "--json", "headRefOid"]
    )["headRefOid"]
    _wait_for_checks(job, head_sha)
    preview = _wait_for_deployment(job, head_sha, "Preview")
    _, _, preview_url = preview
    preview_cwd = Path(worktree) if worktree else _portfolio_root()
    _vercel_curl(preview_url + "/newsletter", preview_cwd)
    _vercel_curl(preview_url + "/sitemap.xml", preview_cwd)
    db.update_publication_job(
        job["id"],
        deployment_status="preview_verified",
        deployment_url=preview_url,
        stage="preview_verified",
    )
    merged = _gh(
        "pr",
        "merge",
        str(pr["number"]),
        "--repo",
        REPOSITORY,
        "--squash",
        "--delete-branch",
        timeout=180,
        check=False,
    )
    updated = _find_pull_request(job["branch_name"])
    if not updated or updated["state"] != "MERGED":
        if merged.returncode:
            raise ReleaseBlocked(
                "GitHub did not allow a normal pull request merge. Review requirements or checks remain; no bypass was used."
            )
        raise ReleaseBlocked(
            "GitHub reported the merge but the pull request state is not yet confirmed."
        )
    return _merge_pull_request(job, updated)


def _deliver_subscriber_digest(job, edition, permalink):
    """Deliver only after production verification; email failure cannot undo publication."""
    import db
    from tools.daily_agent import notify_windows
    from tools.buttondown_draft import publish_verified_edition

    try:
        result = publish_verified_edition(edition, permalink, ROOT / "data" / "buttondown-outbox")
    except Exception as exc:
        db.update_publication_job(
            job["id"],
            stage="production_verified_email_needs_reconciliation",
            error="The edition is public; subscriber email needs provider review ("
            + type(exc).__name__
            + ").",
        )
        db.add_agent_notification(
            "subscriber_delivery_failed",
            "The portfolio edition is live, but subscriber email needs Buttondown review; do not retry until reconciled.",
            issue_id=job["issue_id"],
        )
        notify_windows("SubscriberDeliveryFailed")
        return

    status = result.get("status")
    if status == "queued":
        db.update_publication_job(job["id"], stage="production_verified_digest_queued", error="")
        db.add_agent_notification(
            "subscriber_digest_queued",
            "The verified portfolio edition was queued for the confirmed Buttondown audience.",
            issue_id=job["issue_id"],
        )
        notify_windows("SubscriberDigestQueued")
    elif status == "daily_limit_reached":
        db.update_publication_job(
            job["id"], stage="production_verified_daily_email_limit", error=""
        )
        db.add_agent_notification(
            "subscriber_delivery_skipped",
            "The edition is public; one subscriber digest was already reserved today, so this edition was not emailed.",
            issue_id=job["issue_id"],
        )
    elif status == "disabled":
        db.update_publication_job(job["id"], stage="production_verified_email_disabled", error="")
        db.add_agent_notification(
            "subscriber_delivery_skipped",
            "The edition is public; Buttondown subscriber email is not enabled, so no email was sent.",
            issue_id=job["issue_id"],
        )
    else:
        db.update_publication_job(
            job["id"], stage="production_verified_email_needs_reconciliation", error=""
        )
        db.add_agent_notification(
            "subscriber_delivery_failed",
            "The edition is public; reconcile its Buttondown delivery reservation before any retry.",
            issue_id=job["issue_id"],
        )
        notify_windows("SubscriberDeliveryFailed")


def run_job(job_id):
    import db
    from tools.daily_agent import notify_windows
    from tools.publish_portfolio import public_edition

    if not db.claim_publication_job(job_id):
        return False
    job = db.get_publication_job(job_id)
    heartbeat_stop = threading.Event()

    def heartbeat():
        while not heartbeat_stop.wait(45):
            try:
                db.touch_publication_job(job_id)
            except Exception:
                return

    heartbeat_thread = threading.Thread(
        target=heartbeat, name=f"signal-publication-heartbeat-{job_id[:8]}", daemon=True
    )
    heartbeat_thread.start()
    try:
        # Recheck the exact DB authorization before every recovery attempt.
        authorized_edition = public_edition(
            db.DB_PATH, job["issue_id"], job["published_version"], job_id
        )
        existing_pr = _find_pull_request(job["branch_name"])
        if existing_pr and existing_pr["state"] == "MERGED":
            merge_sha = _merge_pull_request(job, existing_pr)
            portfolio = _portfolio_root()
            _wait_for_deployment(job, merge_sha, "Production")
            _edition, permalink = _verify_vercel_routes(
                job, portfolio, PRODUCTION_ORIGIN, production=True
            )
            db.update_publication_job(
                job_id,
                state="succeeded",
                stage="public_permalink_verified",
                merge_commit_sha=merge_sha,
                deployment_status="production_verified",
                deployment_url=PRODUCTION_ORIGIN,
                public_url=permalink,
                error="",
                finished_at=db.now(),
            )
            notify_windows("EditionPublished")
            _deliver_subscriber_digest(job, authorized_edition, permalink)
            return True
        db.update_publication_job(job_id, stage="preparing_portfolio_branch")
        portfolio, worktree = _prepare_worktree(job)
        commit_sha, _edition, _changed = _stage_and_commit(job, worktree)
        if (
            not _changed
            and _git(
                worktree, "merge-base", "--is-ancestor", "HEAD", "origin/main", check=False
            ).returncode
            == 0
        ):
            merge_sha = _git(worktree, "rev-parse", "origin/main").stdout.strip()
            db.update_publication_job(
                job_id,
                source_commit_sha=merge_sha,
                merge_commit_sha=merge_sha,
                stage="edition_already_on_main",
            )
            _wait_for_deployment(job, merge_sha, "Production")
            _edition, permalink = _verify_vercel_routes(
                job, portfolio, PRODUCTION_ORIGIN, production=True
            )
            db.update_publication_job(
                job_id,
                state="succeeded",
                stage="public_permalink_verified",
                deployment_status="production_verified",
                deployment_url=PRODUCTION_ORIGIN,
                public_url=permalink,
                error="",
                finished_at=db.now(),
            )
            notify_windows("EditionPublished")
            _deliver_subscriber_digest(
                job,
                authorized_edition,
                PRODUCTION_ORIGIN + "/newsletter/" + authorized_edition["slug"],
            )
            return True
        db.update_publication_job(job_id, source_commit_sha=commit_sha, stage="portfolio_checks")
        _portfolio_checks(worktree)
        pr = _create_or_reuse_pr(job, commit_sha, worktree)
        db.update_publication_job(
            job_id,
            pr_number=pr["number"],
            pr_url=pr["url"],
            source_commit_sha=commit_sha,
            stage="pull_request_open",
        )
        merge_sha = _merge_pull_request(job, pr, worktree)
        db.update_publication_job(job_id, merge_commit_sha=merge_sha, stage="production_deployment")
        production = _wait_for_deployment(job, merge_sha, "Production")
        _, _, production_url = production
        _verify_vercel_routes(job, portfolio, production_url, production=True)
        permalink = PRODUCTION_ORIGIN + "/newsletter/" + _edition["slug"]
        db.update_publication_job(
            job_id,
            state="succeeded",
            stage="public_permalink_verified",
            deployment_status="production_verified",
            deployment_url=production_url,
            public_url=permalink,
            error="",
            finished_at=db.now(),
        )
        notify_windows("EditionPublished")
        _deliver_subscriber_digest(job, _edition, permalink)
        return True
    except ReleaseBlocked as exc:
        db.update_publication_job(job_id, state="blocked", stage="blocked", error=str(exc))
        notify_windows("PublicationFailed")
        return False
    except Exception as exc:
        # Do not store command output, source content, credentials or exception text.
        db.update_publication_job(
            job_id,
            state="failed",
            stage="failed",
            error=f"{type(exc).__name__}: the portfolio release stopped safely; inspect the linked release checks before recovery.",
        )
        notify_windows("PublicationFailed")
        return False
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=2)


def start_background(job_id):
    with WORKER_LOCK:
        current = WORKERS.get(job_id)
        if current and current.is_alive():
            return False

        def target():
            try:
                run_job(job_id)
            finally:
                with WORKER_LOCK:
                    WORKERS.pop(job_id, None)

        worker = threading.Thread(
            target=target, name=f"signal-publication-{job_id[:8]}", daemon=True
        )
        WORKERS[job_id] = worker
        worker.start()
        return True


def _supervise():
    import db

    while True:
        try:
            for job in db.get_publication_jobs(100):
                if job["state"] == "queued":
                    start_background(job["id"])
                elif job["state"] == "running":
                    try:
                        from datetime import datetime, timezone

                        age = (
                            datetime.now(timezone.utc) - datetime.fromisoformat(job["updated_at"])
                        ).total_seconds()
                    except (TypeError, ValueError):
                        age = 3601
                    if age > 1800:
                        start_background(job["id"])
        except Exception as exc:
            LOGGER.warning(
                "Publication recovery supervisor iteration failed (%s)", type(exc).__name__
            )
        time.sleep(30)


def start_recovery_supervisor():
    global RECOVERY_THREAD
    with WORKER_LOCK:
        if RECOVERY_THREAD and RECOVERY_THREAD.is_alive():
            return False
        RECOVERY_THREAD = threading.Thread(
            target=_supervise, name="signal-publication-recovery", daemon=True
        )
        RECOVERY_THREAD.start()
        return True
