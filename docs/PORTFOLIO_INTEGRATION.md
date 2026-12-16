# Portfolio integration and cross-repository plan

## Current release workflow — 11 December 2026

The existing KAUSHIK portfolio integration is already on remote `main` at `9d5bb3d52e5f13d0bfd47fbf5a5f568a0e7b22ca`; its latest Newsletter integration checks succeeded ([GitHub run](https://github.com/YellankiKaushik/KAUSHIK/actions/runs/48527521373)), and GitHub records a successful Vercel Production deployment for that exact SHA. The committed `src/data/newsletters.json` remains empty, Buttondown signup stays disabled, and no edition has been released to the portfolio.

Signal Daily's authenticated dashboard now starts the publication worker only after the owner approves and types the exact `PUBLISH TO PORTFOLIO` confirmation for a saved revision. The worker validates the persisted approval snapshot, exports the public allowlist, updates the catalog and sitemap, runs portfolio checks, creates/resumes one scoped GitHub PR, waits for the exact-SHA Vercel preview and CI, and merges through the ordinary repository gate. It then checks the exact production deployment and public archive/permalink. Failure or missing access leaves a recoverable job; no admin merge, force push or manual Vercel deployment is used. The worker never sends subscriber email or calls Buttondown.

The Vercel CLI on this computer was not authenticated during the earlier release verification, so future protected-preview inspection requires valid existing CLI access. The worker reports `BLOCKED` if it is still unavailable; deployment protection remains enabled. See [Daily Agent Operations](DAILY_AGENT_OPERATIONS.md) and the [publication workflow](NEWSLETTER_PUBLISHING_GUIDE.md) for setup and recovery commands.

## Phase 3 local synchronization — 25 October 2026

Chronology: initial integration feature `11969c2c5c513ba279652e777f64c02c90cdb4d2`; dependency-remediation feature `7909c58e409bf316d57d2c2d17c85f6ea144979f`; Phase 2's 60 effective checks verified that exact old preview plus isolated fixtures. Phase 3 now adds uncommitted local removal of unused Zod, route-specific newsletter SEO, canonical metadata alignment and maintenance documentation. **No new commit SHA exists.** Existing preview remains on `7909c58`; production/main remains `fd0f0be68e9434854ffb702928c2fadd92ced17d`. Fresh local results are in [Phase 3 local verification](PHASE_3_LOCAL_VERIFICATION.md), not attributed to the deployed preview.

The owner-selected canonical host is `https://kaaush.vercel.app/`. Vercel project inspection confirmed the existing `kaaushik.vercel.app` alias redirects there with status 307; no routing/alias setting changed. The existing React/Vite reader, Python editor, exporter and subscription architecture were preserved. No service or database was added to Vercel.

The portfolio now documents this reader in `portfolio-docs/NEWSLETTER_ARCHITECTURE.md`, linked from its structure, overview, codebase and update guidance. Approved personal/project facts remain governed by reviewed `portfolio-docs/`; actual editions remain governed by Signal Daily's explicit editorial approval, publication and allowlist export workflow. Documentation edits do not approve news. Neither private Markdown nor SQLite/drafts/subscriber state belongs in public assets.

Public catalog remains `[]`, Buttondown signup disabled, local Ollama private and all email delivery unactivated. Fresh local production dependency gate passes after Zod removal; the full scan retains 6 moderate findings (2 in production). GitHub account clearance and actually executed successful release checks remain unresolved. No commit, push, merge, provider request, publication or deployment occurred.

## Historical integration state — 23 October 2026

23 October 2026. Existing portfolio: https://kaaush.vercel.app/. Confirmed Vercel project `kaushik`, ID `prj_XgrIOPf3xzxQpsZ16fLZLafMd3sn`, team `team_UYEpjjRaObtrYF55SYu5rqUl`. Git access succeeded even though the GitHub connector returned 404. The actual source is React18/Vite7/TypeScript/Tailwind/React Router. Baseline portfolio SHA `fd0f0be68e9434854ffb702928c2fadd92ced17d`; integration feature SHA `11969c2c5c513ba279652e777f64c02c90cdb4d2`, branch `feat/signal-daily-newsletter` in `YellankiKaushik/KAUSHIK`.

Plan executed: inspect both projects; add configured-feed topic ranking and manual source selection; retain the local review gate; export only published, approved snapshots; add static portfolio routes and a homepage section; prepare hosted Buttondown signup/private draft API; build/test; validate an isolated Vercel preview before any production release.

The laptop keeps Python, SQLite, credentials and drafts. Only allowlisted public JSON enters `src/data/newsletters.json`. The static site serves published editions without the laptop. No database or Python server is deployed to Vercel. All existing routes, portfolio data and homepage sections remain. Two existing optional-property type errors were repaired without changing content. The catalog is empty in the committed preview: no real news or fictional acceptance fixture is published there.

Production is unchanged. See [workflow](TOPIC_NEWSLETTER_WORKFLOW.md), [publishing](NEWSLETTER_PUBLISHING_GUIDE.md), [provider](EMAIL_PROVIDER_INTEGRATION.md), [tests](PORTFOLIO_TEST_REPORT.md) and [deployment](PORTFOLIO_DEPLOYMENT_REPORT.md).
