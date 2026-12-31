# Signal Daily development handoff

| | |
|---|---|
| Audit date | 23 December 2026 |
| Repository | `YellankiKaushik/AI-el-bolet-n` |
| Roadmap | [GitHub Issue #2 — Launch Signal Daily as an independent AI newsletter](https://github.com/YellankiKaushik/AI-el-bolet-n/issues/2) |

## 31 December 2026 — reviewed-publication usability candidate

The remote baseline inspected for this change was `a8089c5dc17b39a93f9f4cf440ea8ed2716778bb` (main). All 352 tracked files were reconstructed in an isolated Linux test workspace and matched their Git blob hashes. This was **not** the owner's Windows checkout. No private editorial database, Ollama model, Windows scheduled task, or subscriber data was accessed. The existing 23 December Actions runs were successful; no live website promotion is implied by this source change.

- The daily agent can make at most one fresh correction attempt after ordinary output validation failures; it blocks detected enriched-source prompt injection before generation. The independent human approval and promotion boundaries remain unchanged.
- The optional `--preview-name` argument on `tools/public_editions.py` combines exact-revision export, build and independent artifact verification. It does not modify the human approval gate, push Git changes, deploy Pages or send mail.
- The public builder emits a versioned `latest.json` containing only the latest promoted edition's public summary, or a null edition when the catalog is empty. The separate portfolio can consume this after reviewed promotion without updating its historical JSON.
- All six README gallery images come from the current portfolio-aligned reader/editor in a fictional demo; their manifest records actual bytes, dimensions and hashes. No real edition, subscriber or credential is shown.
- Fresh Linux Python 3.12 verification: 173 tests discovered, 171 passed and two Windows PowerShell tests skipped. Ruff, Bandit, compilation, JavaScript syntax, docs/screenshot audit, release candidate audit, exact empty static build (22 files), and the isolated Chromium synthetic reader at 1440/1024/768/390/320 CSS pixels passed. These synthetic checks are not an actual laptop RSS/Ollama run, live email test or public deployment.

The owner still needs to validate the laptop's actual source/model and schedule, approve the first real edition (or separately establish a bounded unattended editorial policy), and explicitly authorize public promotion. See [zero-cost publication](ZERO_COST_LAUNCH.md) for the current release procedure.

## Current reader release and consolidation - 23 December 2026 (IST)

The portfolio-integrated [Signal Daily](https://yellankikaushik.github.io/AI-el-bolet-n/) reader is live. PRs #1, #3, #4 and #5 are merged, including the independent static publication architecture, daily draft-only agent, release documentation and portfolio design system. The deployed application revision [5ee6e91](https://github.com/YellankiKaushik/AI-el-bolet-n/commit/5ee6e9153598beeaa36d099d4cf8db99e16ee9e5) passed [main release checks](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/51323083826), [Linux container acceptance](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/51323083845) and [manual Pages promotion](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/51324484713). This documentation-only update does not change the reader artifact.

- All four former remote development branches had zero unique commits relative to main, with their tips retained in merged history. Their redundant refs were removed. Older local branches and preserved work were audited; Git metadata remains read-only in the managed workspace. The independent clean test checkout matched the reviewed application content. Do not reset the original working directory or discard private publication work.
- Fresh local verification: 168 Python tests; 51 historical Chromium acceptance checks plus five restart checks; static synthetic reader at 1440, 1024, 768, 390 and 320 CSS pixels in both themes; isolated mocked consent and unsubscribe. All passed. These tests use fictional data only and do not contact SMTP or a signup provider.
- Live browser verification: portfolio newsletter CTA and return link, portfolio-derived branding, fonts, light and dark mode, comet animation, desktop/tablet/mobile geometry, archive search/filter/reset, disabled subscription message, privacy and RSS pages, missing editor path. The empty archive is intentional; actual article content was exercised with isolated fictional editions, not real public publication.

The public website is static. SQLite, the private editor, Ollama, drafts and non-promoted publication data stay on the owner's computer. Real email, subscription activation, off-device encrypted backups and unattended cloud drafting remain unaccepted. Use [zero-cost launch and operations](ZERO_COST_LAUNCH.md) for exact-revision export, reviewed content PR, authorized manual Pages promotion, rollback and scheduling instructions. No portfolio repository change is needed for the reader's current navigation.

The following sections describe the **historical** cleanup baseline, not the current deployment or test count. Keep their evidence and constraints, but follow the current reader summary and zero-cost guide for release decisions.

## Historical cleanup checkout

The verified baseline was commit `d053ed5` on `feat/daily-agent-human-review`, with no tracked or non-ignored untracked changes. The cleanup work is on local branch `chore/repository-cleanup`. The configured `origin` is the Signal Daily repository. The [cleanup inventory](REPOSITORY_CLEANUP_INVENTORY.md) records the file groups reviewed and why historical or private files were retained.

The local application checkout is `AI Newsletter/signal-daily/`. The parent `AI Newsletter/` directory is a workspace, not a Git repository. Open `signal-daily/` as the project in future sessions. `../portfolio/` is a separate repository and was not modified. Parent-level research and reference materials are documented in the parent README; private local workspaces remain under this repository's ignored `.tmp/` and data paths.

Signal Daily is an implemented local newsletter application, not an independently hosted public service. The code includes a portfolio publication bridge that exports authorized editions to the separate KAUSHIK repository and uses its existing Vercel site. It is tested code in this repository, but it is a legacy integration relative to Issue #2's independent-product goal. Keep it intact until the standalone publication path and migration/retirement decision are reviewed. This task did not access or change the portfolio checkout.

## Architecture and implementation map

| Area | Main files | Current implementation and boundary |
|---|---|---|
| Reader and editor UI | `server.py`, `static/app.js`, `static/style.css` | Python serves the public homepage, archive, issue pages and protected editorial interface. Browser code is plain JavaScript; no frontend build step is required. |
| Backend and API | `server.py`, `production.py`, `validation.py`, `config.py`, `instance.py` | Local standard-library HTTP server plus a bounded Waitress production adapter. Admin APIs use authentication, CSRF and input validation. Production proxy/host behavior still needs real-host acceptance. |
| Database and recovery | `db.py`, `tools/database_backup.py` | SQLite stores source stories, editions, edit/history events, subscribers, delivery ledger, agent runs/settings and portfolio publication jobs. WAL, versioned migrations, single-instance protection and backup/restore logic exist. Keep local databases and sidecars private. |
| RSS/news collection | `feeds.py`, `tools/collect_news.py`, `tools/daily_agent.py` | Bounded RSS/Atom collection, URL dedupe, freshness/relevance selection and per-feed errors. Feed failure must stay visible; it must not create substitute stories. |
| AI drafting | `llm.py`, `tools/local_generate.py`, `tools/daily_agent.py` | Structured drafts use a configured local Ollama endpoint and installed model. Requests are restricted to loopback, there is no automatic cloud fallback or model download, and evidence links are retained. The current Ollama installation/model was not checked in this cleanup. |
| Editorial workflow | `db.py`, `server.py`, `static/app.js` | Draft -> review -> approved -> published. Editing invalidates approval; publication requires an explicit human action. Agent runs save drafts only and cannot approve or publish. |
| Publication | `server.py`, `tools/publication_orchestrator.py`, `tools/publish_portfolio.py` | Local website publication is implemented. A separate explicitly authorized worker currently exports approved editions to the portfolio through GitHub/preview checks. No public Signal Daily host was deployed or contacted during this task. |
| Subscription and email | `mailer.py`, `tools/buttondown_draft.py`, `db.py` | First-party opt-in confirmation, unsubscribe, SMTP TLS and delivery reservations are implemented; a Buttondown draft adapter is tied to the existing portfolio permalink. Email defaults off. No live provider delivery or subscriber broadcast was tested. |
| Deployment | `Dockerfile`, `compose.yaml`, `deploy/Caddyfile`, `deploy/Dockerfile.caddy`, `production.py` | A single-writer Waitress/Caddy deployment shape and persistent volume configuration are present. The October 2026 reports retain prior Linux container evidence; this cleanup did not rerun Docker or verify an external URL. |
| Tests and CI | `tests/`, `.github/workflows/tests.yml`, `.github/workflows/container-acceptance.yml` | Unit/HTTP, workflow, migration, recovery, consent, delivery and publication tests plus Windows/Linux Python CI and Linux container acceptance workflow. External SMTP/model behavior is mocked in unit tests. |
| Operations and contributor guidance | `docs/`, `CONTRIBUTING.md`, `AGENTS.md` | Setup, configuration, editor, operations, security, testing and historical evidence guides. Start future work with this handoff, `docs/PROJECT_STATUS.md`, and the relevant active guide. |

## What is implemented

- Local reader site and authenticated editor, including archive search and issue pages.
- RSS/Atom ingestion, source evidence, locally configured Ollama generation, structured-output checks and draft-only daily agent controls.
- Versioned SQLite storage, history, explicit review/approval, immutable published editions, local backup and restore.
- Optional consent-based email flow and delivery safety controls, disabled by default.
- Portfolio publication integration with explicit authorization, exact revision checks, scoped export and recovery logic.
- Prepared Docker, Waitress and Caddy configuration; GitHub CI and a substantial retained evidence archive.

These are implementation findings from the repository and local tests, not claims that all external integrations are currently operational.

## What remains incomplete or unverified

- No independently hosted Signal Daily public service, canonical Signal Daily URL, persistent production volume, installed monitoring or encrypted off-host backup has been accepted.
- Real sender/domain configuration, mailbox acceptance, subscriber operations and live SMTP/Newsletter-provider behavior remain unverified. Email is off by default.
- A hosted service cannot reach laptop loopback Ollama. Issue #2 requires a deliberate hosted-generation or secure local export/import choice; no paid model calls or provider decision were made here.
- The legacy portfolio bridge and Buttondown adapter still target the portfolio path. Their later handling belongs to a reviewed roadmap phase, not this cleanup.
- Existing historical QA/release reports are dated October 2026. Their counts and deployment checks are prior-run evidence, not the current baseline.
- The current unit suite completed with **147/147 passing** on the installed Python 3.11.9 by adding the existing local `.tmp/checks/` package directory to `PYTHONPATH`. That directory supplied Waitress 3.0.2 and the declared development tools; the interpreter's installed timezone data was tzdata 2025.3, while the project pins 2026.6. This is a test workaround, not a repaired isolated environment. A direct Python run without the overlay reproduced the previous 8 Waitress import errors.
- The `python`/`python3` Windows Store shims and `py` launcher were unusable in this environment. The ignored root `.venv/` points at an inaccessible Microsoft Store Python 3.13.14 runtime and was preserved. A Python 3.11.9 repair candidate was created, but installing the pinned requirements failed because DNS could not resolve the package index. The candidate was removed after that failed attempt; no global Python installation was changed. The historical `.tmp/fresh-venv/` (Python 3.12.14) and `.tmp/checks/` package directory remain available. See the cleanup inventory for check results and removable generated cache paths.

## Local development

Use the Windows setup in [GETTING_STARTED.md](GETTING_STARTED.md). A normal local setup uses Python 3.11 or 3.12, Git and Ollama; the app itself does not need a frontend build or Docker. The standard commands are:

```powershell
py -3 tools/setup_local.py
.\Start-Local.ps1
```

Keep `.env` private and choose an already installed local Ollama tag. On an environment with project dependencies installed, run:

```powershell
py -3 -m unittest discover -s tests -v
py -3 -m ruff check .
py -3 -m ruff format --check .
py -3 -m compileall -q db.py server.py production.py instance.py feeds.py llm.py mailer.py config.py validation.py run.py tools tests
node --check static/app.js
py -3 tools/check_docs.py
py -3 tools/release_audit.py
```

See README.md for the complete CI-aligned commands, including Bandit and dependency auditing. For this machine, first restore access to the configured package index, then create a fresh Python 3.11.9 environment and install `requirements.txt` plus `requirements-dev.txt`. Verify the pinned dependencies and all checks in that environment before deciding whether the old `.venv/` is disposable. Do not use global package installation as a workaround.

## Security boundaries

- Keep `.env`, `.venv`, `data/`, SQLite/WAL/SHM files, `backups/`, `local-drafts/` and `.tmp/` private. Their contents were not read, copied, migrated or deleted. The cleanup inventory lists the specific empty/failed temporary paths and reproducible caches that were removed.
- Keep Ollama on loopback. Do not expose port 11434, the development server, SQLite or backup files to the internet.
- Preserve authentication, CSRF, rate limits, URL/output validation, source provenance and the mandatory human review/approval gate.
- Never send real email, publish actual editions, enable production delivery, or treat a successful SMTP/provider API response as inbox delivery without explicit owner acceptance.
- A production SQLite deployment needs one writer, durable local storage, verified backups and a restore drill. Docker/Caddy config in the repository alone does not prove these conditions.
- Keep provider/API secrets server-side, outside Git and out of logs. Historical evidence files may contain operational details; preserve their existing publication redactions.

## What Codex must preserve

1. Work only in the `signal-daily/` repository for product changes. The parent workspace is not a Git repository and the portfolio remains separate; do not modify it as part of Signal Daily tasks.
2. Preserve all private local data, user drafts, subscriber state, backups, ignored workspaces, Git history and existing branches.
3. Preserve the existing Python/SQLite architecture and public behavior unless an approved roadmap task demonstrates a specific need to change them.
4. Preserve exact-revision human approval before publication. The daily agent must remain draft-only.
5. Keep local Ollama private and retain source references and factual review boundaries.
6. Keep email, subscriptions and deployment disabled/unconfigured until the owner accepts their external configuration and end-to-end checks.
7. Treat the portfolio publishing path as existing legacy code with active tests; remove or replace it only in a reviewed implementation step after the standalone path is accepted.
8. Keep old engineering/security/testing evidence and licensing notices unless their ownership, provenance, dependencies and replacement are demonstrated.
9. Do not reuse October test reports as current test results. Record the current interpreter, dependencies, exact commands, failures and scope.
10. Do not commit, push, merge, deploy or publish without the separately required owner approval.

## Next steps from Issue #2

1. For the next implementation task, record a hosting decision only after verifying durable storage, HTTPS, a long-running Python service, private environment variables and backup support. Keep the existing one-writer Python/SQLite app unless evidence requires a change.
2. Prepare a reader-only independent pilot first: canonical public Signal Daily URL, archive/permalinks, access-restricted editor, durable storage, backup/restore, health checks and rollback. Do not rely on the portfolio as the newsletter host.
3. Decide between first-party SMTP and a provider-managed newsletter service based on verified sender requirements and consent ownership. Issue #2 says no custom domain is available: verify provider-managed sender requirements and do not assume Resend can broadcast without a sender domain. Keep sending disabled until an owner-controlled mailbox accepts the explicit end-to-end test.
4. Extend the scheduled research pipeline as draft-only with observable run history, failure handling and idempotency. Decide how hosted operation obtains model output without exposing laptop Ollama or making surprise paid calls.
5. After the independent URL is live and verified, handle the portfolio link in a separate, reviewed portfolio change. Retire the old portfolio publication integration only after its replacement, existing data and route/SEO impact are resolved.
