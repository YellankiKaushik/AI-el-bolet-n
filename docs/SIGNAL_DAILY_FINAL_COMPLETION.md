# Signal Daily — final completion report

**Audit date:** 16 December 2026 (IST)
**Audited checkout:** `feat/daily-agent-human-review`
**Reference remote feature commit:** `5c1e7c1efbf650c48dc6b4767164efe6cac98475`
**Reference newsletter main:** `3feb8af50c18ef69dd8f5d01061a12ad7fb31b8d`
**Portfolio main verified through GitHub:** `cb5080817da27a7c57cf4b8d17e377f5c893c52a`

## Completion matrix

| Requirement | Existing implementation | Actual verification and status | Remaining defect / action |
|---|---|---|---|
| Quiet Windows startup and terminal root cause | Hidden PowerShell launchers, bounded private logs and guarded updates for verified Signal Daily tasks; existing Ollama startup shortcut. | **Partial.** Startup task registry could not be inspected. Startup shortcut targets installed `ollama app.exe`; the terminal's exact cause remains unconfirmed. | On desktop, inspect only Signal Daily scheduled tasks and Ollama shortcut, update tasks, then confirm no pop-up at sign-in or missed-run recovery. |
| 07:00 / 19:00 IST schedule, missed runs and duplicate prevention | Default schedule record, hidden task wrapper, `StartWhenAvailable`, limited user task, `IgnoreNew`; update now refreshes actions and trigger times. | **Partial.** Task registry and recurrence unavailable. Dry run tried 25 configured endpoints; all failed DNS, no issue/model call. | Pass dry run on normal desktop, update tasks, verify no duplicate task/process and observe recurring run. Laptop must be on and signed in. |
| Local Ollama and Gemma 4 E4B | Agent uses installed local Ollama endpoint and configured `gemma4:e4b`; no paid/cloud fallback. | **Partial.** Ollama 0.34.4 installed; hidden server log said `127.0.0.1:11434`. `ollama list` was blocked with `WinError 10013`; model presence/inference unverified. | Run `ollama list`, confirm model, then pass a real-source dry run from desktop. No model download was triggered. |
| Current internet research and requested topic coverage | 30 curated RSS/Atom feeds covering models, coding, agents, research, open source, developer tools, MCP, infrastructure, security, hackathons, credits and Indian AI; bounded first-party retrieval for up to six stories. | **Partial.** Retrieval enforces robots rules, HTTPS/public IP checks, same-host redirects and size/time caps. Live collection fetched 0/25 in this environment due DNS failures. It is curated-source coverage, not unrestricted internet search. | Run on the normal internet connection and inspect source availability and first-party excerpts. |
| Accurate, concise, source-linked editions | Publication/update dates separated; direct source links and private article excerpts surfaced; public issue page labels source publication date when available. | **Partial.** Date parsing, extraction boundaries and date display passed offline regression tests. No live news was collected or generated. | Review an actual edition's dates and claims against its original sources. |
| Manual run, pause/resume and operational notifications | Dashboard controls, agent run history, pause/resume settings, Windows toast notifications and persistent logs. | **Partial.** Offline tests pass; dashboard launch printed its startup banner, but health check timed out and browser returned `ERR_CONNECTION_REFUSED`; no listener/process remained. | Start dashboard in normal desktop session and verify manual run, pause/resume, ready/failure notifications. |
| Editorial review, editing, revisions and rejection | Draft/review/approved/rejected states, direct editing, written revision request, revision history and approval invalidation on edit/regeneration. Agent cannot approve itself. | **Partial.** State and stale-version protections passed regression tests; no live dashboard button-flow was possible. | Personally exercise edit, revision feedback, reject and approve only the exact reviewed revision. |
| Authorized portfolio publication | Existing worker rechecks exact approved snapshot, exports public-only fields, uses scoped portfolio PR/normal checks/protected preview, verifies production routes and avoids unsafe duplicate retries. | **Partial / externally blocked.** GitHub feature/main SHAs verified. Current portfolio main remains `cb5080817da27a7c57cf4b8d17e377f5c893c52a`; local checkout is stale but worker fetches remote main and uses an isolated worktree. No current release flow was run. | Verify GitHub/Vercel auth. If required, use `vercel login`. Approve and authorize the exact edition, then verify deployment; no protection bypass. |
| Public real newsletter edition | Portfolio pages and catalog integration exist. | **Missing.** Remote `src/data/newsletters.json` is `[]`; no real news was approved or published. | Owner reviews and explicitly authorizes exact edition before production publication. |
| Public signup, confirmation and unsubscribe | Portfolio signup is gated by `VITE_BUTTONDOWN_USERNAME`; hosted provider is intended to handle confirmation/unsubscribe. | **Not active.** No audience/username configured; local subscriber table contains zero records. | Configure hosted audience and portfolio production setting; verify confirmation/consent and unsubscribe without bulk sending. |
| Approved subscriber notifications | Opt-in Buttondown sender runs only after production verification, records edition revision, caps at one digest/IST day and holds ambiguous sends for reconciliation. Defaults off. | **Not active / unverified.** No API key or confirmed entitlement; no email sent. | Decide account/plan, configure private API key, enable explicitly and authorize a real owner inbox test. |
| Security and regression checks | Release tests, workflow security checks, private DB separation and local-only app/Ollama design. | **Partial.** 59 focused offline tests passed (47 release + 12 portfolio), Ruff/Python/JS/PowerShell/docs/release-audit checks passed. Full suite: 140 tests, 32 errors from loopback denial (`WinError 10013`) and missing `waitress` in eight HTTP test setups. Bandit is not installed. Prior CI success predates these edits. | Run updated branch CI and local HTTP/Waitress acceptance in desktop environment; review latest findings before merge. |
| Optional Caddy/VPS deployment | Separate Docker proxy image; not used by laptop agent or static portfolio workflow. | **Failed security gate.** Linux container workflow passed app-image/runtime acceptance then failed Trivy scan of `signal-daily-proxy:acceptance`. Recorded package evidence includes `go-jose/v3 3.0.5`; [upstream GHSA-mgcc-cww5-fp2q](https://github.com/go-jose/go-jose/security/advisories/GHSA-mgcc-cww5-fp2q) marks it High and has no patched v3 version. | Do not deploy VPS proxy. Revisit only after dependency migration removes v3 and strict image scan passes. This does not block local drafting/static portfolio. |
| GitHub source release and owner acceptance | Feature branch `feat/daily-agent-human-review`; audited refs match reference SHAs. | **Partial.** Changes remain local and uncommitted; no PR or merge; owner has not reviewed real news or exercised live UI. | Commit and push after review checks, run current branch CI, then merge only after explicit owner release authorization. Complete personal acceptance checklist below. |

## Current data and safety

The private SQLite database was inspected without migration or content disclosure: four existing editions are drafts, and the subscriber and delivery tables are empty. No backup was needed because no database schema or records were changed. Credentials, draft text, email addresses and database content were not added to Git. The scheduled dry run made no production database writes. No real subscriber or owner test email was sent; no generated news was approved or deployed.

The public portfolio catalog on remote main was `[]`. The local portfolio checkout is far behind remote main; the publication orchestrator fetches `origin/main` and builds an isolated worktree, so it must not use that checkout's stale branch as a release base. GitHub/Vercel production authentication and a successful current-code release were not verified.

## What changed in this audit

- Fixed Atom date selection and added separate publication/update date handling.
- Added bounded, robots-aware retrieval of primary source pages and included its private evidence in local Gemma generation and dashboard review.
- Added visible source publication dates to public issue pages.
- Added quiet Windows task launchers with bounded logs and guarded in-place task updates.
- Corrected schedule task updates to refresh trigger times together with runner actions; added desktop notifications when the runner fails before Python can start.
- Added a Buttondown subscriber digest path that runs only after exact production verification, defaults off, caps delivery at one per IST day and does not blindly retry ambiguous sends.
- Added regression coverage for date correctness, retrieval boundaries, public date labels, digest idempotency and the daily cap.

## Owner acceptance checklist

After the feature code is committed and available in this checkout:

1. In PowerShell at the repository root, run `.\tools\schedule_agent.ps1 -Action Test`. It must finish with a successful isolated dry run.
2. Run `.\tools\schedule_agent.ps1 -Action Update` and `.\tools\local_dashboard.ps1 -Action Update` to install/update only the current user's Signal Daily tasks.
3. Open `http://localhost:8787/admin`, log in with the password stored privately in `.env`, and run **Run agent now**. Review the generated unapproved issue, source links and dates.
4. Try a revision request and rejection. Do not approve until the claims match the sources.
5. If satisfied, approve and deliberately authorize the exact revision for portfolio publication. Verify the public archive, permalink, sources and sitemap.
6. Configure subscriptions only after creating the hosted provider audience and reviewing its current plan. Keep subscriber email off until its entitlement and consent flow are confirmed.

See the [practical user guide](USER_GUIDE.md) for pause/resume, schedule changes, recovery, subscription setup and task removal.
