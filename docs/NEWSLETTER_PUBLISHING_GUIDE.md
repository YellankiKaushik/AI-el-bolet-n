# Signal Daily publication workflow

The AI agent can only collect sources, validate a draft and place it in the private review queue. It cannot approve, authorize, export, commit, push, merge, deploy or send mail.

## Review and authorize

1. Open <http://localhost:8787/admin> and sign in. In **Agent operations**, choose **Review draft**.
2. Verify each original source, publication date, claim, number, attribution and implication. Edit or request an AI revision if needed. A revision always returns to `DRAFT` and must be reviewed again.
3. Submit the saved draft for review. The displayed revision number is checked by the server; any content save invalidates its earlier review and approval.
4. To approve without publishing, use **Approve reviewed edition**. To make the exact reviewed revision public through the portfolio release process, use **Approve and publish to my portfolio**. Confirm the warning and type exactly `PUBLISH TO PORTFOLIO`.

The publication action creates a durable job tied to the issue ID, exact revision, approval event and content snapshot hash. It publishes locally, then the worker exports the allowlisted public article, updates `src/data/newsletters.json` and `public/sitemap.xml`, validates the preserved catalog, runs portfolio build/type/security checks, and stages only those two files. It pushes a dedicated content branch and opens or resumes one PR against the latest portfolio `main`. GitHub CI and the Vercel preview must pass for that exact commit before normal merge. After merge, the worker waits for the exact production commit and checks the archive, direct permalink and sitemap.

## Release gates and recovery

- No user confirmation, deadline, scheduled run, AI response or retry can substitute for the exact dashboard confirmation.
- Edits after approval reset the edition to a new draft revision. Published revisions are immutable.
- A rejected revision cannot be resubmitted unchanged.
- The worker never force-pushes, bypasses protected branches or required reviews, uses an admin merge, runs a manual Vercel deployment, changes aliases, or touches Buttondown/SMTP.
- Vercel CLI access is needed to inspect the protected preview while keeping deployment protection enabled. If that access, a required review, checks or deployment confirmation are missing, the job stops as `BLOCKED` with the PR and failure stage in **Agent operations**.
- If a release fails or blocks, open its PR from the dashboard and inspect its existing branch, checks and deployment. Use **Check or retry release** only after the reported gate is clear. Retry reuses the same job and checks remote state before any push or merge.
- A merged release that has not reached production remains recoverable from the stored merge SHA. The worker rechecks its exact deployment before declaring success.

## Public data boundary

Only the published edition's title, topic, introduction, closing, story text, publisher, source URL, source date, public slug, publication time and version are exported. Email subject, source excerpts/private notes, drafts, rejection history, database, credentials, logs, subscribers and approval internals are excluded. Existing catalog editions are retained; duplicate IDs/slugs and conflicting revisions are rejected. An authorized publication updates the matching detail-page URL in the sitemap as well as the archive.

GitHub CLI and Git credentials, Node/npm, the repository's normal workflow checks, Vercel Git integration and authenticated Vercel CLI access must already be available locally. The worker does not store access tokens in the repository. See [Daily Agent Operations](DAILY_AGENT_OPERATIONS.md) for setup, schedule, backups and exact Windows commands. Subscriber email and Buttondown remain separate and disabled.
