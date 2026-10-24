# Explicit publication to the portfolio

## Phase 3 maintenance clarification — 25 October 2026

This guide explains a future explicitly authorized publication; Phase 3 did not approve or export any real or fictional edition. Portfolio personal facts are governed by reviewed `portfolio-docs/`, while edition content requires this private editorial/export process. Editing Markdown, SEO, dependencies or a synthetic fixture never grants editorial approval or permission to send email.

The portfolio's canonical reader host is `https://kaaush.vercel.app/`, confirmed by owner direction and Vercel's existing redirect configuration. Its local SEO now derives detail titles/descriptions only from the matching public export; missing editions have absent-edition metadata and no canonical URL. Metadata changes remain uncommitted over feature HEAD `7909c58`; the existing preview still serves that old committed SHA and cannot accept new local changes. Production remains `fd0f0be68e9434854ffb702928c2fadd92ced17d`.

Before a later release, authorize commits/pushes separately, verify the exact new protected-preview SHA, and require actual successful release checks. The last GitHub run executed no steps and current account clearance is unverified. Keep the catalog empty and `VITE_BUTTONDOWN_USERNAME` unset unless real content/signup actions have separately completed their approval and live acceptance gates. Email requires the independent [activation checklist](EMAIL_ACTIVATION_CHECKLIST.md). See [Phase 3 local verification](PHASE_3_LOCAL_VERIFICATION.md) for current local checks; historical results below retain their original dates.

## Original explicit export workflow — 23 October 2026

23 October 2026. Publication is deliberate: edit → review → approve → publish locally with email disabled → export → inspect JSON diff → feature commit → Vercel preview → approved production release. Local publication alone does not update the portfolio.

```powershell
python tools/publish_portfolio.py --database PRIVATE_DATABASE --issue ID --version CURRENT_PUBLISHED_VERSION --output PORTFOLIO/src/data/newsletters.json
```

The adapter reads SQLite with `mode=ro`, checks current published state/version and matching approval history, then exports a public allowlist only. It omits email subject, authentication/session configuration, subscriber rows, private drafts and internal source descriptions. Public fields are ID, version, slug, publication date, topic, title, introduction, closing and source-backed story text/URLs/dates. Stable identity is scoped to the authoritative Signal Daily database; do not mix unrelated databases into one catalog.

An exclusive destination lock and atomic replacement avoid overlapping writers. Identical repeat exports are no-ops; stale versions, conflicting IDs/slugs and unapproved states fail. The command never commits, pushes, sends mail or changes the private edition. A crashed writer may leave a lock: verify no exporter is active before manually removing only that destination lock. Never overwrite a publication to conceal a correction; create/review a new edition or design an explicit correction workflow.

In the portfolio checkout review `git diff -- src/data/newsletters.json`, commit on a feature branch, push, build and test a Vercel preview. Do not merge the feature branch or promote a preview containing fictional test content. Existing Vercel Git integration may deploy the production branch automatically. Keep local Ollama private. The committed catalog remains empty until the first real edition receives explicit editorial authorization.
