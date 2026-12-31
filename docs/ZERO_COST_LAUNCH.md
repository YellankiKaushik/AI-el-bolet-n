# Zero-cost Signal Daily launch

The owner requires INR 0 in service charges, no paid storage, model APIs, domains, overage, payment method or automatic upgrade. The updated [Issue #2](https://github.com/YellankiKaushik/AI-el-bolet-n/issues/2) supersedes the [historical paid-host experiment](STANDALONE_LAUNCH.md). The Python/SQLite editor and Ollama remain on the owner's laptop. Public hosting is static; the public website does not have an editor, database, API server, or direct model access. The portfolio remains a separate repository; its live newsletter link now points to the independent reader.

## Free service decision (21 December 2026)

| Service | Verified public documentation | Decision |
|---|---|---|
| [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) | Free for public repositories, project hostname without custom domain | Selected and verified live: [Signal Daily](https://yellankikaushik.github.io/AI-el-bolet-n/). |
| [Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) | 1 GB published-site limit, soft 100 GB/month traffic, 10-minute deployment timeout; service may rate-limit | Site build caps output at 100 MB, no paid fallbacks. Noncommercial free reader, not e-commerce or SaaS hosting. |
| [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage) | Standard hosted runners are free for public repositories | Manual release workflow, public repo guard, standard Ubuntu runner and one-day artifact retention. Keep paid runners/storage/overages disabled; owner verifies account and repo settings. |
| [Buttondown pricing](https://buttondown.com/pricing) | First 100 active subscribers free; published prices assume at most one full-list message per day. Automation, RSS email and several extras are paid | Conditional only: no paid features, no payment method, no auto-upgrade. No verified hard cap or billing behavior for this account; keep signup closed until confirmed. |
| [Buttondown account review](https://docs.buttondown.com/account-review), [signup](https://docs.buttondown.com/building-your-subscriber-base), [double opt-in](https://docs.buttondown.com/double-opt-in), [sender setup](https://docs.buttondown.com/welcome-to-buttondown) | Hosted/embedded HTML form, default confirmed opt-in, account verification/review, provider sender domain available | Form implemented but disabled. Provider account, quota and delivery unverified. No API key or custom domain needed for native signup. |

If Pages becomes unsuitable or quotas are reached, pause deployment or keep the current static website. Do not switch to a paid service. If Buttondown cannot guarantee zero spend, keep the subscribe page in RSS-only mode; evaluate a different free provider only with equivalent no-billing guarantees. The archived Render experiment is **not** an authorized fallback.

## Local build and editorial workflow

Start the editor with `Start-Local.ps1` or the existing background dashboard. `run.py` defaults to `STATIC_PUBLICATION_MODE=true` and email off. This mode blocks the legacy portfolio publication and subscriber send/signup endpoints, without disabling the local AI agent. The existing approval and version checks remain in force. Do not expose localhost or port 11434. Check that your private `.env` uses the actual local database and an installed Ollama Gemma tag. No private configuration is needed by the Pages build.

1. Run the existing daily agent in the editor or use [daily agent operations](DAILY_AGENT_OPERATIONS.md). Only the owner may install/enable scheduled tasks. Review original sources and evidence, edit, submit for review, approve the exact saved revision, then choose **Publish locally for static export**. This marks the edition published in the private SQLite database. It does not deploy, send mail, or create a GitHub change.
2. Copy the issue ID and **published revision** shown in the local editor. From the repository, run the following using the actual private DB path and actual IDs (the numbers are examples only):

```powershell
python tools/public_editions.py --database data/signal_daily.db --issue-id 42 --version 4 --confirm 'EXPORT PUBLISHED EDITION'
```

The export reads SQLite in read-only mode, requires matching approval and published snapshots, checks the exact version and content, requires a separate explicit confirmation, and writes only an allowlisted public record to `public_content/editions/<slug>.json`. Repeated identical export does not overwrite anything. Conflicts, invalid links/dates, missing fields and recognized credentials fail closed. Do not export or commit hypothetical demo content or private information. Inspect the JSON before staging; the digest is an integrity checksum, not a cryptographic proof of authorization. The remote build has no access to private approval history and relies on the reviewed export/change being authentic. Never manually invent the approval fields or digest to bypass the editor.

3. Build and independently verify into a new ignored directory (choose an unused path each time). Alternatively, combine steps 2–3 with the optional preview name on the exact same export command:

```powershell
python tools/public_editions.py --database data/signal_daily.db --issue-id 42 --version 4 --confirm 'EXPORT PUBLISHED EDITION' --preview-name issue-42-v4
python -m http.server 8796 --bind 127.0.0.1 --directory .tmp/issue-42-v4
```

Use the actual edition ID, version and configured database; choose a fresh preview name. Browse [the local static preview](http://127.0.0.1:8796/AI-el-bolet-n/) and stop the server with Ctrl+C. If the build fails after export, the valid immutable export remains local; fix the failure and retry with a fresh name. This does not authorize a commit, push or public promotion. The separate build commands remain available:

```powershell
python tools/build_public.py --output .tmp/pages-review-01
python tools/build_public.py --output .tmp/pages-review-01 --verify
```

The build accepts only `public_content/settings.json` and the edition directory. It creates only public HTML, feed, sitemap, robots, `.nojekyll`, a versioned `latest.json` summary and explicitly allowlisted reader assets; it does not copy the repository, SQLite, private evidence, secrets, API code or unpublished drafts. Verification regenerates expected bytes and rejects any other file or changed/missing content. The public settings are non-secret; do not include credentials. `latest.json` has schema version 1 and either a null edition for an empty catalog or the latest published title, topic, introduction, publication time and slug. It does not include private draft metadata or a duplicate edition catalog. A consumer should derive the edition link from the known independent site URL and validated slug. The summary appears on the live site only after promotion. The static archive is searchable client-side and remains readable without JavaScript. The project path is baked into links, assets and canonical URLs; `robots.txt` is available at the project path (robots directives are origin-root scoped by crawlers, so submit the project sitemap directly). The custom 404 includes a route back to the archive.

4. Review the export and site changes locally. Commit only the public edition JSON on an appropriate publication branch, review and approve a PR, then authorize merging separately. There is no automatic Pages deployment on push, PR, schedule, or AI run. The release workflow requires a manually authorized main-branch revision.

## Reviewed GitHub Pages promotion (initial empty reader already live)

Pages was enabled with GitHub Actions as its source, HTTPS on the default project hostname and the `github-pages` environment restricted to `main`. The initial intentionally empty deployment passed; see release acceptance below. Do not repeat cleanup or initial activation. No paid runners, custom domain, or secrets are required.

1. For a subsequent edition or settings change, review the scoped PR and confirm all required checks and approvals on the exact revision. Merge normally only with owner authorization. Verify merged-main CI and that the reviewed revision is still the intended deployed source.
2. With the owner's separate publication authorization, open Actions → **Promote reviewed Signal Daily reader** → Run workflow on `main`. Type `PUBLISH REVIEWED READER`. The workflow runs regression, Ruff, release and docs audits; checks the Pages base path; builds and verifies the allowlisted artifact; and uploads only that directory. The separate deployment job has Pages/identity-token write permissions. No AI or email calls occur.
3. Verify the deployment result and actual external HTTPS URL, homepage, archive, RSS, sitemap, mobile navigation, 404 and absence of private paths. For a newly approved edition also verify its exact text, links and metadata; an empty site is a valid initial release. Never publish fictional fixtures.
4. Rollback: use a reviewed revert of the public change and repeat manual promotion and external checks. Do not overwrite immutable edition JSON or rewrite history. Keep private SQLite backups off Git and Pages. Portfolio promotion remains separate.

## Subscription activation (blocked pending account/inbox review)

The source settings default to `{"signup_enabled": false, "buttondown_username": null}`. In disabled state there is no email form and readers can follow RSS. To test the form, create/verify an owner-controlled Buttondown account in its dashboard, wait for account review, confirm the sender is the Buttondown-managed domain and the free plan has a hard stop before charges. Do not add a payment method or opt into paid extras/automation. Confirm explicitly with the provider how the 100-active-subscriber limit behaves and whether subscriptions can automatically be closed at the limit. **Do not enable public signup if a no-overage guarantee is unavailable.** A static form cannot enforce the provider's subscriber count; monitor the account and close enrollment at or before a conservative threshold (e.g. 90) using the provider's controls as well as the website setting.

For an authorized test only, use a private/local synthetic rendering with the public username and enabled form (no tokens); the native POST goes directly to Buttondown and exposes browser validation plus provider success/error and confirmation. Verify one controlled mailbox can subscribe, confirm, receive one explicitly approved test newsletter, and unsubscribe. Verify suppression. Do not test with another person's email. Only then review a settings change using the actual provider username and `signup_enabled: true`, and manually promote it. Keep broadcasts manual in the Buttondown dashboard, no more than one full-list email per day and below the cap. Existing `tools/buttondown_draft.py` is legacy portfolio-specific and is not invoked by this path. No API keys are needed, no automatic broadcast is implemented, and no parallel subscriber list is created.

## Local and cloud AI

The existing daily agent already implements curated HTTPS RSS, date/freshness and duplicate rejection, topical selection/ranking, origin evidence, structured output validation and unsupported-claim heuristics, private draft persistence, failed-source and run history, overlap prevention, pause/resume, manual rerun, and separate collection-only and draft-only idempotent slots. These deterministic checks are not a substitute for human fact checking. Windows scheduling works only while the laptop, local scheduler and Ollama are available; it cannot run when the laptop is powered off. `tools/export_agent_draft.py` supports the private draft handoff. The generator does not approve, deploy or email.

| Unattended candidate | Verified limit / risk | Decision |
|---|---|---|
| [GitHub scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) | May be delayed; automatically disabled after 60 days without activity in public repos. Public logs/build artifacts cannot serve as private draft storage. | No cloud draft scheduler or public draft artifact. |
| [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing), [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) | Some models offer free input/output with account-specific limits, content may be used to improve products on free tier. Paid billing/prepay is distinct. | No account or keys verified; do not send private prompts or drafts. |
| [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) | Workers Free 10,000 neurons/day and fail on quota excess; some models require paid billing. Account/private draft storage and operational limits still need acceptance. | Plausible future free-only option, no connection made. |
| Local Gemma/Ollama | Runs without hosted inference charge; machine uptime needed. | Retained, no model downloads or cloud fallback. |

Fully unattended cloud drafting remains blocked until a no-payment-method account, hard free-only caps, secure private draft store and access controls, and owner approval are verified together. No secrets should enter public logs/artifacts. Fail safely rather than upgrade or expose the local endpoint.

## Portfolio-integrated reader acceptance - 23 December 2026 (IST)

PR #5's reader redesign was merged into main and the application revision [5ee6e91](https://github.com/YellankiKaushik/AI-el-bolet-n/commit/5ee6e9153598beeaa36d099d4cf8db99e16ee9e5) was deployed using the existing [manual Pages workflow](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/51324484713). Both main CI workflows passed; the verified empty production artifact contains 21 allowlisted files. The new reader was observed through the live portfolio CTA and back-to-portfolio link, at desktop, tablet and mobile widths. Light/dark appearance, archive controls, privacy, the empty RSS feed, the disabled subscribe page and the missing public editor were checked. No private editor or subscriber database is part of the static site. Real editions require a separate approved publication change; real email remains disabled.

See [development handoff](DEVELOPMENT_HANDOFF.md) for current validation and branch maintenance. The initial release evidence below is retained as a historical record.

## Initial release acceptance - 21 December 2026 (IST)

The initial empty reader is live at [Signal Daily](https://yellankikaushik.github.io/AI-el-bolet-n/). PR #3 merged into the daily-agent branch, followed by PR #1 into main. The deployed source is [24abdd9](https://github.com/YellankiKaushik/AI-el-bolet-n/commit/24abdd9aac60704d145f75ff735d80e7cae299f8). Merged-main [release checks](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/50820688369), [container acceptance and scans](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/50820688499) and [manual Pages promotion](https://github.com/YellankiKaushik/AI-el-bolet-n/actions/runs/50821454295) all passed. The release used standard runners on a public repository, default HTTPS hostname, no paid services or purchased domain. Pages source is GitHub Actions and its deployment environment accepts only main. The local final suite passed 168 tests and the deterministic empty artifact contained 12 allowlisted files. Live desktop/mobile homepage/archive, search and reset, signup-disabled state, RSS, sitemap, robots, privacy and missing routes were observed. No private editor, database, environment file or draft was returned at the tested public paths. No approved real edition or email has been published. The managed shell's fresh RSS collection and loopback probes failed, but the browser verified the private editor health and Ollama's actual loopback model list, including the configured Gemma model. A genuine earlier scheduled private draft was present, source-checked and revised for human review; no new live inference was performed in this session. Cloud drafting and Buttondown remain blocked pending free-only account and privacy verification. Portfolio navigation is proposed separately in [KAUSHIK PR #8](https://github.com/YellankiKaushik/KAUSHIK/pull/8), not deployed as part of this release.

The local Git metadata remains read-only in this managed session; remote merges were performed through the authorized GitHub integration. Fetch and switch to main in a normal owner terminal only after confirming a clean worktree. Do not reset or delete existing branches. Current hosted service spend for the reader is ₹0 within verified free limits; local electricity and existing internet access are not measured. No paid fallbacks; if limits are reached, pause promotion or continue serving the existing static reader.

## Historical local verification (before initial Pages release)

The managed workspace has read-only Git metadata: `git add` could not create `index.lock`. No commits, branch changes, pushes or deployments were performed. Reopen the repository with authorized Git write access; do not change operating-system ACLs or remove Git locks to bypass this restriction.

The original `.venv` was preserved. The ignored `.tmp/standalone-venv` uses Python 3.12.14 and the exact pinned runtime/development packages, without a `PYTHONPATH` overlay. It is usable for local checks in this session; its interpreter belongs to the local runtime and is not portable to another machine. The prior Python 3.11.9 package-index DNS problem was not repaired systemwide. `ollama list` could not reach the loopback service; no live inference was tested.

The full local regression suite passed 167 tests (156 before these changes). The empty real-content input built and independently verified 12 public files. Offline Chromium checks exercised a separate synthetic artifact at 1440px and 390px: homepage, archive, issue, subscribe, 404, filtering, keyboard skip link and native email validation. They did not contact the live candidate hostname or Buttondown. No formal WCAG certification or real delivery test has been performed.

To repeat the synthetic browser checks, use an installed Playwright/Chromium runtime and an unused ignored directory name:

```powershell
python tools/public_reader_fixture.py --name public-browser-check
node tools/public_reader_browser.cjs .tmp/public-browser-check/site
```

These fixtures must never be copied into `public_content` or uploaded to Pages.
