# Daily Agent Operations

The local agent collects current public RSS/Atom records, ranks fresh source evidence, asks the installed loopback Ollama model for a draft, validates its shape and detectable claims, then saves a private **DRAFT**. It never approves, publishes, exports, or emails. You must review the original sources and exact saved revision yourself.

## Start Signal Daily

From the repository root in PowerShell:

```powershell
$env:SIGNAL_DAILY_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
.\Start-Local.ps1
```

Open <http://localhost:8787/admin> and sign in with the private `ADMIN_PASSWORD` in `.env`. `Start-Local.ps1` binds to loopback and keeps email delivery off. Ollama starts at sign-in on this computer; confirm the configured `OLLAMA_MODEL` tag with `ollama list`. Signal Daily checks Ollama's local model list before generation and stops if the tag is missing; it does not pull weights or use a cloud fallback.

To make the private dashboard start hidden after your Windows account signs in, test and install its separate limited-rights task:

```powershell
.\tools\local_dashboard.ps1 -Action Test
.\tools\local_dashboard.ps1 -Action Install
.\tools\local_dashboard.ps1 -Action Start
.\tools\local_dashboard.ps1 -Action Status
```

Use `-Action Stop` to stop only the Python process from this checkout and `-Action Remove` to remove its sign-in task. This does not change other startup apps or power settings. Open the private review queue at <http://localhost:8787/admin>. The dashboard and twice-daily tasks require this computer to be on and your Windows account signed in; sleep or power-off prevents collection until Windows resumes or the next available trigger.

If you do not have a project virtual environment yet:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
$env:SIGNAL_DAILY_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
```

## Run and review

Run a real manual edition from the repository root:

```powershell
& $env:SIGNAL_DAILY_PYTHON .\tools\daily_agent.py --edition manual
```

The command collects configured and curated first-party feeds, uses the configured time window and category list, and saves a draft only when enough eligible stories pass validation. If structured model output or ordinary deterministic quality checks fail, the agent may make one fresh correction attempt within its time budget. It blocks detected prompt injection in enriched evidence before generation, does not retry detected privacy/markup failures or unavailable model service, and saves no failed draft. Attempts and findings remain visible in private run history; passing automated checks is not independent factual verification. Output reports bounded run metadata; the article evidence and run history are in the private Agent tab at <http://localhost:8787/admin>. Do not paste the report or draft into a public issue.

For collection without AI generation:

```powershell
& $env:SIGNAL_DAILY_PYTHON .\tools\daily_agent.py --collect-only
```

For a full source/model/validation test that uses temporary SQLite storage and leaves live stories, issues, runs, and notifications unchanged:

```powershell
& $env:SIGNAL_DAILY_PYTHON .\tools\daily_agent.py --edition morning --dry-run --min-stories 3
.\tools\schedule_agent.ps1 -Action Test
```

The second command is the required scheduler preflight. It performs the same isolated current-news draft test, then records local hashes so installation is refused if agent code changes afterward.

The Agent tab shows current/last/next execution, model loopback status, categories, selected story evidence, validation findings, failed sources, notifications and recent run history. Open **Review draft** to inspect its saved revision and source excerpts. Open every original link and independently check dates, attribution, numbers, and implications before review.

### Editing, approval and rejection

- Save edits first. Any save invalidates prior review/approval.
- Submit the exact saved content for review, then explicitly approve that revision. The agent cannot invoke either transition.
- An AI revision uses only the configured local model. It saves a new draft and invalidates any previous approval; review it from the beginning.
- Rejection records an audit event and prevents the unchanged revision from entering review again. Edit the content or request a new AI revision before submitting a different revision.
- **Publish locally for static export** publishes only to the server currently running Signal Daily. With the local launcher this is localhost. The public static reader is updated separately.
- The agent does not contact portfolio, Buttondown, SMTP, GitHub, or Vercel.

## Configure feeds, topics and story limits

Edit the private `.env` and restart the application/agent process. Existing `RSS_FEEDS` controls the base feeds. The agent adds curated official RSS/Atom feeds; optional `AGENT_EXTRA_FEEDS` adds more in the format `Label|https://feed.example/rss`. Only public HTTPS destinations are allowed; redirects and resolved addresses are checked. Do not place access tokens in feed URLs.

`AGENT_CATEGORIES` is a comma-separated list of category keys documented in `tools/daily_agent.py` (`CATEGORY_TERMS`). `AGENT_WINDOW_HOURS` sets the freshness window from 1 to 168 hours. `AGENT_MIN_STORIES` and `AGENT_MAX_STORIES` set the edition range, capped at six. `AGENT_MAX_SOURCES` is capped at 30. Story counts are upper bounds; the agent does not invent stories to fill an edition.

For a one-off run, use `--category` (repeatable or comma-separated), `--window-hours`, `--min-stories` and `--max-stories`. Supported edition names are `manual`, `morning` and `evening`.

## Windows Task Scheduler

The default recurring times are **07:00 and 19:00 Asia/Kolkata**. Both jobs generate only a draft. They run for the signed-in Windows user with limited rights, require that account to be signed in and local Ollama to be available, and use `StartWhenAvailable` for missed triggers. A run-level database lease prevents overlap; completed editions are idempotent for each local calendar day; Task Scheduler retries nonzero exits twice at five-minute intervals. A missing Ollama model or feed failure is recorded; no model is installed automatically.

Run the isolated preflight first, then install:

```powershell
.\tools\schedule_agent.ps1 -Action Test
.\tools\schedule_agent.ps1 -Action Install
.\tools\schedule_agent.ps1 -Action Status
```

Use these controls:

```powershell
.\tools\schedule_agent.ps1 -Action Pause
.\tools\schedule_agent.ps1 -Action Resume
.\tools\schedule_agent.ps1 -Action Remove
```

The authenticated Agent tab pause/resume controls invoke the same Task Scheduler operation and persistent guard. They do not elevate privileges or silently change other tasks.

To change the scheduled times, re-run the dry-run test, then install with explicit times:

```powershell
.\tools\schedule_agent.ps1 -Action Test
.\tools\schedule_agent.ps1 -Action Install -MorningTime 07:00 -EveningTime 19:00
```

The Windows computer's local time zone must be India Standard Time. The scheduler script refuses installation when it is not. To pause safely, stop new triggers with **Pause**; any in-progress run may finish as a draft.

## Backup and recovery

Back up before upgrading or changing schema:

```powershell
& $env:SIGNAL_DAILY_PYTHON .\tools\database_backup.py backup .\data\signal_daily.db .\backups\signal-daily-$(Get-Date -Format yyyyMMdd-HHmmss).db
& $env:SIGNAL_DAILY_PYTHON .\tools\database_backup.py check .\backups\<backup-file>.db
```

Backups contain private subscriber data and drafts. Keep them in encrypted, access-controlled storage. Restore always targets a new database path; see [the production runbook](PRODUCTION_RUNBOOK.md#backups-restoration-and-daily-operations).

Inspect status without printing credentials:

```powershell
& $env:SIGNAL_DAILY_PYTHON .\tools\daily_agent.py --status
.\tools\schedule_agent.ps1 -Action Status
```

If a run fails, review its Agent tab error and source list, confirm the Ollama app is running with the expected installed model tag, then rerun manually. The lease recovers stale interrupted runs after 30 minutes. A retry can create another draft only after a successful run; inspect the queue before any retry.

## Public reader and portfolio publication boundary

Follow the [zero-cost launch and operations guide](ZERO_COST_LAUNCH.md) for the active publication path: review and approve the exact saved revision, publish locally, export only that reviewed published revision, build and verify the static preview, then open a content pull request and explicitly authorize GitHub Pages promotion. The independent public reader is the source of truth; its public-only `latest.json` endpoint is suitable for the portfolio's latest-edition preview without exporting private content or requiring separate portfolio edits for each edition.

The older portfolio publication worker and `tools/publish_portfolio.py` are retained for compatibility and historical jobs, not the recommended publication path for new editions. No unattended run may invoke that worker or bypass the exact-revision approval and Pages promotion gates. No subscriber email is sent.

Local Windows notifications announce that a private draft/revision is ready, a run/source failed, or an authorized portfolio release succeeded/failed. They contain no draft text or credentials. External notification providers, Buttondown activation and subscriber email delivery remain disabled.
