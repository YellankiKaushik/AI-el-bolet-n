# Signal Daily repository cleanup inventory

| | |
|---|---|
| Audit date | 21 December 2026 |
| Root | `signal-daily/` under the AI Newsletter workspace |
| Verified remote | `https://github.com/YellankiKaushik/AI-el-bolet-n.git` (displayed without credentials) |
| Baseline | `d053ed5` on `feat/daily-agent-human-review`; clean tracked worktree |
| Cleanup branch | `chore/repository-cleanup` |

## Decision summary

At the verified baseline the repository had **319 tracked files totaling 4,434,777 bytes**. The pre-existing cleanup work on this branch was preserved. No tracked file was deleted or moved. This pass removed only identified generated caches/temp paths and one obsolete parent-level diagnostic log; it did not remove private databases, drafts, credentials, backups, evidence, screenshots, nested repositories or user research. The two cleanup documents remain reviewable, untracked files. Historical source/evidence was kept when provenance or dependency status was uncertain.

## Classification (A-G)

| Class | Paths and current purpose | Decision |
|---|---|---|
| A. Essential application files | Root Python modules, `static/`, `deploy/`, `Dockerfile` and `compose.yaml`; reader/editor, APIs, storage, feed/AI/email services and prepared deployment | Keep; used by the application and regression tests. |
| B. Essential development files | `tests/`, `tools/`, `.github/workflows/`, `requirements*.txt`, `pyproject.toml`, `.env.example`, `.gitignore`, `.dockerignore`, `.gitattributes` | Keep; referenced by CI, setup, operating guides or test imports. |
| C. Required documentation | `AGENTS.md`, `CONTRIBUTING.md`, `README.md`; setup, user, configuration, architecture, operations, security, troubleshooting and current handoff docs under `docs/` | Keep; navigation now points to a concise handoff and this inventory. |
| D. Historical documentation | Dated reports/checklists and `docs/HISTORY.md`, `MASTER_REPORT_INDEX.md`, `COMPLETE_PROJECT_STATUS.md`, `REPORT_PUBLICATION_SUMMARY.md` | Keep and label as historical; reports preserve decisions, tested revisions and release/security evidence. |
| E. Generated artifacts | Tracked `docs/engineering-evidence/`, `qa-evidence/`, portfolio/release evidence, `reports/evidence/`, screenshot gallery/archive and manifest; ignored caches and test workspaces | Keep tracked evidence and uncertain outputs. Removed only explicitly verified caches and the empty/failed temporary Python directories listed below. |
| F. Sensitive/private local data | Ignored `.env`, `data/`, `backups/`, `local-drafts/`, SQLite/WAL/SHM files, private `.tmp/` workspaces and local credentials | Protect. No secret values or database/content files were opened, copied, migrated or deleted. |
| G. Unknown or potentially unused | Portfolio publication/Buttondown integration and its routes/tests; historic preview evidence | Keep and investigate during the standalone roadmap. Code and tests still reference it, so it is not demonstrably unused. |

## Inventory

| Path | Current purpose | Decision | Dependency/reference evidence | Risk if removed |
|---|---|---|---|---|
| `server.py`, `static/` | Reader pages, archive, admin pages and APIs; browser behavior and styling | Keep | App entry and HTTP tests | Breaks the product UI or API. |
| `db.py`, `feeds.py`, `llm.py`, `mailer.py`, `validation.py` | SQLite state/migrations, RSS/Atom, local AI, consent/email and shared validation | Keep | Imported across server, tools and tests | Data loss or broken publication/security flows. |
| `config.py`, `instance.py`, `run.py`, `production.py`, `Start-Local.ps1` | Private config loading, process lock, local launcher and production transport | Keep | README, startup scripts, tests and deployment config | Changes startup, proxy/security or single-writer guarantees. |
| `Dockerfile`, `compose.yaml`, `deploy/` | Prepared application container, persistent volume and Caddy HTTPS proxy | Keep | Container acceptance workflow and operations guides | Removes current deployment path and security settings. Runtime is not currently deployed. |
| `.github/workflows/` | Release/test matrix and Linux container acceptance | Keep | GitHub Actions workflow definitions | Removes active CI and deployment acceptance coverage. |
| `.env.example`, `requirements*.txt`, `pyproject.toml`, `.gitignore`, `.dockerignore`, `.gitattributes` | Safe configuration template, pinned dependencies/checks, private-data exclusions and repository/container behavior | Keep | Setup, CI, tooling and container build | Could expose private data or make local/CI behavior non-reproducible. |
| `tests/` | Unit, HTTP, production, migration, security, recovery, publication and docs regressions | Keep; generated `tests/__pycache__/` removed after checks | Test suite and CI | Loses behavior and security regression coverage. The final 147-test run passed using the local package overlay described below. |
| `tools/` | Setup, daily agent/scheduling, collection, backup, smoke checks, audits, demo, screenshot and portfolio publication utilities | Keep | Code imports, tests, CI and operating guides | Several scripts are active or safety-sensitive; no orphan was proven disposable. |
| `tools/publication_orchestrator.py`, `tools/publish_portfolio.py`, `tools/buttondown_draft.py`, `tools/portfolio_acceptance.cjs` | Existing portfolio/preview and Buttondown integration | Keep; investigate in future roadmap work | `server.py`, publication tests, portfolio tests and portfolio/email docs refer to these paths | Removing now breaks implemented, tested behavior and can disrupt an existing publication path. They are legacy relative to Issue #2 but not dead code. |
| `CONTRIBUTING.md`, `AGENTS.md`, `README.md` | Project instructions, safety rules, product setup and developer navigation | Keep; README links updated | Root project instructions and onboarding | Replacing them risks losing operational/security constraints. |
| `docs/GETTING_STARTED.md`, `USER_GUIDE.md`, `DAILY_AGENT_OPERATIONS.md`, `LOCAL_TESTING_GUIDE.md`, `TROUBLESHOOTING.md` | Local setup, editor/agent workflow and manual diagnosis | Keep | Linked from README and used for operation | Removes actionable onboarding and troubleshooting. |
| `docs/ARCHITECTURE.md`, `CONFIGURATION.md`, `PROJECT_STATUS.md`, `PRODUCTION_RUNBOOK.md`, `PRODUCTION_OPERATIONS.md`, `DEPLOYMENT_GUIDE.md` | Current system design, settings, status boundaries and future host operations | Keep; clarified status links | Referenced by product docs and operators | Could erase security, limitations or future deployment instructions. |
| `docs/REA-CODEX-WORKFLOW.md` | Original reference-investigation scope and Codex constraints | Keep | Root instructions and README context | Removes evidence/scope constraints for future research. |
| `docs/HISTORY.md`, `MASTER_REPORT_INDEX.md`, `COMPLETE_PROJECT_STATUS.md`, `REPORT_PUBLICATION_SUMMARY.md` | Index and reconciliation of dated reports and evidence | Keep | README, architecture, status and report links | Makes report provenance and current-vs-historical distinctions harder to verify. |
| Other top-level `docs/*REPORT*.md`, `*CHECKLIST*.md`, `*VERIFICATION*.md`, `*INTEGRATION*.md`, `*HANDOFF*.md` | Dated QA, security, dependency, deployment, portfolio, publication and release records | Keep as historical records | Indexed/cross-linked from `HISTORY.md`, `MASTER_REPORT_INDEX.md` and detailed reports | Deletion would discard revision-specific decisions, release, security or test evidence. |
| `docs/engineering-evidence/`, `docs/qa-evidence/` | Historical browser, accessibility, security, local integration and test evidence | Keep | Linked from final test/status reports and index | Removes source-run and acceptance evidence. Several files are byte-identical across named evidence sets; identical bytes do not prove interchangeable provenance. |
| `docs/portfolio-evidence/`, `docs/portfolio-release-evidence/` | Historical preview/production checks for the old portfolio integration | Keep; historical | Referenced by portfolio integration/release reports | Removes evidence for an existing tested integration and its releases. |
| `docs/reports/evidence/`, `docs/reports/inventory.json` | Dated documentation-publication, source-CI and release provenance | Keep | Report publication summary and master index | Breaks the record of what revision an older report describes. |
| `docs/screenshots/` and `docs/screenshots/archive/` | Current README gallery, provenance manifest and older captures | Keep | README and screenshot manifest/check | Loses visible examples, provenance or named historical captures. |
| `docs/examples/synthetic-newsletter.json` | Explicitly fictional import/test fixture | Keep | Manual test and importer examples | Removes safe sample content for tests/onboarding. |
| `LICENSE`, `LICENSES/`, `NOTICE` | Existing license and attribution records | Keep | README badges and repository notices | Legal/provenance risk; never treat as generated clutter. |
| `.env`, `.venv/`, `.tmp/`, `data/`, `backups/`, `local-drafts/` | Existing private configuration, environments, local stores, drafts and scratch/test workspaces | Preserve; only the specific generated temp paths recorded below were removed | Listed as ignored by Git; `.gitignore` protects these classes | May contain credentials, SQLite/WAL/SHM, subscriber data, drafts, backup copies and user-created evidence. |
| Parent `portfolio/` | Separate KAUSHIK portfolio checkout beside this repo | Out of scope; untouched | Separate sibling directory; no cleanup command targeted it | Cross-repository changes would violate the task boundary. |

## Parent workspace inventory

The parent `AI Newsletter/` directory is **not a Git repository**. It contains two independent Git checkouts: `signal-daily/` and `portfolio/`. The parent README now directs future Signal Daily sessions to open `signal-daily/` and documents the sibling materials.

| Parent path | Purpose and findings | Decision, dependency and removal risk |
|---|---|---|
| `signal-daily/` | Active Signal Daily repository and all application source, tests, docs and private local paths. It also contains ignored scratch workspaces and two clean nested verification repositories under `.tmp/`. | Keep as the only application source. Preserve branches, ignored data and nested repos. Removing or moving it would disrupt development and private work. |
| `portfolio/` | Separate KAUSHIK Git repository, on its own feature branch, with a clean status at inspection. | Keep and leave untouched. Its repository files and local dependencies are outside this cleanup. |
| `reference/` | 4,349 files / 56,747,659 bytes, including the REA 6.7.0 source archive and unique `PRODUCTION_READINESS_REPORT.md`. | Keep: unique reference material; not an app runtime dependency. Removing it could lose the original source snapshot and report. |
| `testing/` | Three small files (1,782 bytes): synthetic-workspace instructions and ignore policy; no generated test output. | Keep: documents the safe test-workspace convention. |
| `.tmp/` | Three unique PR1 Docker/image scan JSON evidence files, 292,490 bytes total. | Keep as historical security evidence. No active runtime dependency was found, but provenance is useful. |
| `signal-daily-comprehensive-research.md` | Unique, 100,782-byte research notes for the product. | Keep: user-authored source material; not an application dependency. |
| `README.md`, `.gitignore` | Parent workspace navigation and local ignore policy. | Keep. README was clarified; `.gitignore` was inspected and left unchanged. |
| `debug.log` | 636-byte Chromium diagnostics log dated 2 November 2026. No source, script or documentation reference was found; it contained only old browser/network/graphics diagnostics. | Deleted as obsolete diagnostic output. `debug.txt` was not present. |

The private/ignored `signal-daily/.tmp/` tree was not recursively cleaned. It contains local user data and QA material. In particular, the clean `fresh-source` and `remote-verification` nested repositories, test workspaces, databases, screenshots, browser dependencies and historical QA outputs remain. The root `.venv/` also remains because a replacement could not be installed in this network environment.

## Removals performed

| Exact path | Classification and evidence | Result / recovery |
|---|---|---|
| Parent `debug.log` | Old Chromium diagnostic output, no references found, not needed by an active project process | Permanently deleted as untracked parent workspace output; no Git recovery at the parent because it is not a repository. |
| `signal-daily/.tmp/container-python-temp/` | Empty generated directory; no source/docs/workflow reference | Removed; no content to recover. |
| `signal-daily/.tmp/python311-repair-candidate/` | Created in this session to test Python 3.11.9 environment repair. Pinned dependency installation failed on package-index DNS, so the candidate was incomplete and held no user data. | Removed after confirming creation and contents; no project source was changed. |
| `signal-daily/.ruff_cache/` | Reproducible Ruff cache generated by checks | Removed; tools can recreate it. |
| `signal-daily/.tmp/__pycache__/`, `signal-daily/tests/__pycache__/`, `signal-daily/tools/__pycache__/` | Reproducible Python bytecode caches from checks/tests | Removed; Python can recreate them. |

No folder was moved to recovery storage. No tracked source, docs, tests, deployment configuration, historical evidence or portfolio file was deleted. Generated cache paths may reappear when tools are run; they are ignored by Git.

## Python environment and verification

- Working interpreter used: installed Python 3.11.9 invoked by its full executable path. `python`/`python3` Windows Store shims did not launch; `py -0p` found no registered runtimes.
- The ignored repository `.venv/` points to an inaccessible Microsoft Store Python 3.13.14 runtime. It was not removed or overwritten.
- A new Python 3.11.9 candidate was created, but `pip install -r requirements.txt -r requirements-dev.txt` could not resolve the configured package index because DNS lookup failed. The incomplete candidate was removed. No global Python packages were changed.
- The final unit suite ran with the local `.tmp/checks/` package directory on `PYTHONPATH`: **147 tests, 147 passed, 0 failures/errors**. It supplied Waitress 3.0.2 and declared dev tools. Python's installed tzdata was 2025.3, while `requirements.txt` pins 2026.6; therefore the run verifies app/unit behavior but is not a clean exact-pin environment reproduction. The prior unoverlaid run produced 8 Waitress import errors. One first rerun in this pass also pointed `PYTHONPATH` one directory too deep and repeated those 8 import errors; the corrected command passed all tests.
- Passed checks: `python -m compileall -q db.py server.py production.py instance.py feeds.py llm.py mailer.py config.py validation.py run.py tools tests`; `ruff check .`; `ruff format --check .`; `node --check` for `static/app.js`, `tools/capture_screenshots.cjs`, `tools/acceptance_browser.cjs`, and `tools/portfolio_acceptance.cjs`; Bandit on application modules and `tools/`; `python tools/check_docs.py` (60 Markdown files, 544 local links, 6 screenshots, no findings); `python tools/release_audit.py` (321 candidates, no findings); and `git diff --check`.
- Not run: Docker/container acceptance and external live host, RSS/model, SMTP or provider checks. No real email, publication or deployment was performed. Package installation and dependency-index audit remain blocked by DNS.

## Final Git candidate comparison

| Measure | Baseline | After this pass |
|---|---:|---:|
| Tracked files | 319 | 319 |
| Tracked working-tree bytes | 4,434,777 | 4,434,850 |
| Reviewable tracked plus non-ignored untracked files | 319 | 321 |
| Reviewable bytes, including the two untracked cleanup documents | 4,434,777 | 4,466,567 |

The repo remains on `chore/repository-cleanup`. Three tracked documentation files are modified; the two cleanup documents are untracked and unstaged. There are no tracked deletions, staged changes or application-source changes. The small tracked byte increase is documentation navigation/status wording; the larger reviewable total includes the two new handoff/inventory documents. Ignored private files are excluded from these Git-candidate counts.

## Duplicate and obsolete-file findings

- Hash comparison found identical files between `docs/engineering-evidence/` and `docs/qa-evidence/`, including named browser captures, browser JSON and accessibility outputs. Other repeated accessibility JSON files and paired browser result files are also byte-identical. They remain because reports and filenames identify particular snapshots/routes; deleting one would discard named provenance. No duplicate screenshots were removed.
- The report files explicitly identify earlier snapshots and link to later assessments. `docs/HISTORY.md` and `docs/MASTER_REPORT_INDEX.md` already provide a historical navigation layer. The README now routes current development to `DEVELOPMENT_HANDOFF.md` and prior evidence to those indexes.
- `tools/local_dashboard.ps1` and its background helper are referenced from active operation docs/tests. The portfolio publishing and Buttondown code is imported by server/tests and documented. No unreferenced script was safely removable.
- `.gitignore` already excludes `.env` except `.env.example`, SQLite variants/sidecars, backups, drafts, caches, `.tmp/` and `.venv/`. No pattern change was needed.
- `tools/check_docs.py` reported no missing local paths or anchors at baseline; no broken Markdown links were identified for cleanup.

## Files requiring owner approval before future removal

No removal is required to finish this cleanup. Before a later standalone-product change removes or replaces the portfolio path, review the behavior, stored jobs and rollout impact for `tools/publication_orchestrator.py`, `tools/publish_portfolio.py`, `tools/buttondown_draft.py`, portfolio publication endpoints in `server.py`, and `tests/test_portfolio.py` / `tests/test_publication_orchestrator.py`. Review portfolio-specific evidence and docs together, including `docs/PORTFOLIO_INTEGRATION.md`, `docs/PORTFOLIO_DEPLOYMENT_REPORT.md`, `docs/PORTFOLIO_RELEASE_READINESS.md`, `docs/LIVE_PORTFOLIO_VERIFICATION.md`, and `docs/portfolio-evidence/` / `docs/portfolio-release-evidence/`. This is a roadmap decision, not housekeeping.

Keep all files under private ignored data paths listed above unless the owner explicitly identifies a specific file and authorizes handling it.
