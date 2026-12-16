# User guide

Signal Daily is a browser workbench for a human editor. AI prepares a draft; you decide what is accurate and when it should be published. This guide describes the current controls, including what is intentionally unavailable.

## Reader pages

Open [the homepage](http://localhost:8787). **Home** returns there; **Archive** lists published editions. **All editions** and the cards open the archive/individual editions. On narrow screens the redundant Home link is hidden; the wordmark still returns home.

The archive supports **Search editions**, **Topic**, **Search** and pagination. Searches match saved title/introduction text. Draft, review and approved editions remain private. A reader page includes the introduction, numbered stories, why-it-matters sections, source links and closing note. An empty archive is normal before your first publication.

![Fictional published edition showing the reader page](screenshots/published-edition.png)

*Synthetic demo data, captured from the real application on localhost. These are not real published news claims.*

## Enter the workbench

Open [the editor](http://localhost:8787/admin), enter `ADMIN_PASSWORD` from your private `.env`, and choose **Unlock workbench**. There is no username, signup or password recovery flow. Repeated failed attempts are throttled. **Log out** invalidates current sessions; a server restart also requires a new login.

The dashboard shows cached **NEWS SOURCES**, all **UNPUBLISHED** editions, **PUBLISHED** editions and active confirmed **SUBSCRIBERS**. Its tabs are **Editions**, **AI agent**, **Source feed**, **Import local draft** and **Publishing setup**.

![Actual dashboard with fictional edition states](screenshots/editor-dashboard.png)

## Daily Windows operation

The private dashboard is `http://localhost:8787/admin`. The sign-in task is intended to start it after you sign in to Windows. Updated launch scripts keep its console hidden and write operational output to the ignored `data/logs` folder. The morning and evening tasks create drafts only; they never approve or publish.

The registered tasks passed a controlled run on 16 December 2026. Use these commands when installing tasks or when the scheduler reports that code changed since the last successful preflight. The first command uses isolated storage and must pass before the schedule can be installed or updated.

```powershell
.\tools\schedule_agent.ps1 -Action Test
.\tools\schedule_agent.ps1 -Action Update
.\tools\local_dashboard.ps1 -Action Update
```

The default triggers are **07:00 and 19:00 Asia/Kolkata**. To change them, pass both times to the update command after its dry run, for example `-Action Update -MorningTime '07:30' -EveningTime '19:30'`. The tasks run only while the laptop is on and your Windows account is signed in. `StartWhenAvailable` catches missed triggers after sign-in. If an update refuses a task because its path or run-as account differs, inspect that exact task in Task Scheduler; do not replace an unrelated task.

In **AI agent**, choose **Run agent now** for a manual run. Review the latest execution and the private run history there. Scheduled runs write `data/logs/agent-morning.log` or `agent-evening.log`; dashboard output is in `data/logs/dashboard.log` and `dashboard-error.log`. Ollama must be installed and running locally with the configured model. A missing model or failed network source is recorded as a failure; the agent does not download a model or use cloud AI.

### Review, revise, reject and publish

Open **AI agent → Pending review → Review draft**. Check the headline, summary, why-it-matters text and original link for each story. Distinguish a preprint submission from its feed announcement and label early access or nightly builds accurately. The original-page excerpt stays private. Edit the fields and choose **Save as draft**, or enter feedback under **Private instructions for a new local AI revision** and choose **Generate a new unapproved revision**. Use **Reject this revision** for unwanted content.

Choose **Submit for review**, confirm the saved revision, then choose **Approve reviewed edition**. To start the public release, choose **Authorize portfolio publication** and enter **PUBLISH TO PORTFOLIO**. **Publish on this local reader** applies only to the Windows dashboard's local reader. The portfolio worker exports only public edition fields and checks the GitHub pull request, protected preview, production page and sitemap. Follow the job in **Portfolio releases** and use **Check or retry release** after fixing any reported blocker.

### Subscriptions, notifications and recovery

The public portfolio subscription form requires a Buttondown account and its `VITE_BUTTONDOWN_USERNAME` production setting. Confirmations and unsubscribe handling are hosted by the provider, so signup can remain available while your laptop is off. The account and production setting are not configured yet.

Subscriber email after a verified public release is separately off by default. It requires an owner-managed `BUTTONDOWN_API_KEY` and `BUTTONDOWN_AUTO_SEND=true` in the private local configuration. When enabled, the outbox sends at most one digest per IST day and records the exact edition revision; an uncertain provider response is held for reconciliation instead of being resent. A new Buttondown account may need a paid plan for API integrations, so check the account entitlement before enabling this setting. Do not paste the key into GitHub or Vercel browser variables.

Windows notifications report a ready draft, failed execution, source warning, successful public release and subscriber-delivery outcome. In the **AI agent** tab, **Pause scheduled execution** and **Resume scheduled execution** pause/resume the recurring triggers; the equivalent PowerShell controls are `-Action Pause` and `-Action Resume`.

To stop only the dashboard process for this checkout, run `.\tools\local_dashboard.ps1 -Action Stop`. To remove its sign-in task and the two recurring tasks, run `.\tools\local_dashboard.ps1 -Action Remove` and `.\tools\schedule_agent.ps1 -Action Remove`. Removing tasks preserves drafts and run history. The foreground `Start-Local.ps1` launcher remains available for interactive diagnosis; use Ctrl+C in that terminal to stop it.

## Prepare your first edition

### Collect and select

In **Source feed**, click **Refresh news sources**. Results report additions and feed errors. Zero additions can mean deduplication found only already cached URLs. Records include publisher, date, description where available and **Original story** links. Invalid/out-of-window records can be excluded, so a reachable feed need not contribute articles.

Select relevant checkboxes and choose **Generate selected with Gemma**. The client uses up to eight selected records and returns one to six stories. On **Editions**, **Generate with Gemma** instead selects recent cached sources automatically. Ollama must be running locally with the configured installed tag. Generation can take time; wait for completion and avoid duplicate clicks. Errors never trigger a cloud fallback.

The **AI agent** tab runs the bounded collector and local model as one pipeline. It records story evidence, freshness, category and source failures, then places a passing edition in the private review queue. **Run agent now** creates only an unapproved draft. The separate Windows schedule is opt-in and must pass its isolated dry-run check first; see [Daily Agent Operations](DAILY_AGENT_OPERATIONS.md) for configuration, install, pause, recovery and removal commands.

### Start or import without AI

**+ New blank edition** creates an incomplete draft for writing manually. **+ Add another story** adds fields; **Remove** removes that draft item. Complete content and sources are required before review.

For JSON, choose **Import local draft**, paste/upload a complete file, then **Import as unapproved draft**. Invalid JSON shows an error and does not create an edition. An incoming status cannot bypass the draft gate. A complete [fictional example](examples/synthetic-newsletter.json) is available for an isolated demo workspace.

The local CLI is another option:

```powershell
py -3 tools/local_generate.py --output local-drafts/edition-UNIQUE-NAME.json
```

Choose a new filename. The CLI creates the parent directory, refuses overwrites and does not publish or save into the app database. Import its file to edit it in the workbench.

### Edit and preview

Open an edition row. Edit **Issue title**, **Email subject**, **Topic**, **Opening / editorial introduction**, each story's **Headline**, **Summary (fact-checked)**, **Why it matters**, **Source name**, **Source URL**, and **Closing note**. “Fact-checked” is an instruction for you, not a claim that the AI verified the prose.

![Editable fictional draft with source fields](screenshots/newsletter-editor.png)

Select **Save as draft**. Expand **Preview saved edition**, **Collected source evidence** where available, and **Edition history**. Preview shows the saved revision; save first to see changes. The evidence is a feed excerpt and may be incomplete. Open the original links yourself and check attribution, dates, numbers and implications.

![Saved fictional draft preview](screenshots/newsletter-preview.png)

Unsaved edits disable approval/publication. Saving an edition in review/approved state resets it to draft. A stale save from another tab is rejected; reload the latest saved version and reconcile your changes. There is no autosave or unsaved-navigation protection.

## States, review and publication

| State | Available editorial decision |
|---|---|
| DRAFT | Edit/save, inspect saved preview, **Submit for review** |
| REVIEW | Check the saved revision, **Approve reviewed edition**, **Return to draft** or **Reject this revision** |
| APPROVED | **Request revision**, or deliberately publish after your final check |
| PUBLISHED | Read-only fields and **View published edition**; no edit/takedown UI |

Submitting for review saves the current content first. Incomplete fields/invalid sources block review. Saving, requesting a revision or AI regeneration returns the edition to draft and invalidates approval. Rejection is recorded in history and the rejected unchanged content cannot be resubmitted; edit it and submit the changed revision for a new review. Approval is recorded against the exact displayed version, but the same configured account can perform both review and approval; there are no independent editor roles.

With mail disabled, the local app's final control is **Publish online only** and its confirmation states no messages will be sent. On a loopback-only laptop this publishes to localhost, not the internet. If you intentionally deploy the self-hosted app with working, explicitly enabled SMTP, its control becomes **Publish + notify subscribers** and attempts the first delivery batch immediately. This SMTP path is separate from the hosted Buttondown audience used by the public portfolio. Never approve/publish real news just to test a button-use the isolated demo.

After publication, check the homepage, **Archive** and **View published edition**. Published content is immutable; there is currently no correction/delete UI, so decide on your correction policy before releasing real content.

## Local and public subscribers

There are two separate subscriber systems. The private/local Signal Daily app includes its own signup, SQLite consent records and SMTP delivery controls. The public portfolio signup is hosted by Buttondown and gated by its `VITE_BUTTONDOWN_USERNAME` production setting. Configuring SMTP in the local `.env` does not enable portfolio signup or public Buttondown email.

The current Buttondown pricing page lists the first 100 subscribers as free and API access on all plans; its base pricing describes up to one email per day to the full subscriber list. API-created subscribers default to double opt-in. Check [current pricing](https://buttondown.com/pricing), [API availability](https://buttondown.com/features/api) and [subscriber creation](https://docs.buttondown.com/api-subscribers-create) before setup. This project has no configured Buttondown audience or account, so its current entitlement and end-to-end hosted confirmation/unsubscribe flow remain unverified.

In the local app, reader signup uses the email form, then a one-use confirmation link valid for 24 hours. Only active confirmed records are eligible for editions. Unsubscribe GET shows a confirmation page; a POST changes consent. The email's one-click unsubscribe also uses POST.

The dashboard shows the active subscriber count. **There is no subscriber list, bulk import/export, per-address management or deletion screen.** Consent/delivery behavior is implemented in the backend and tests. Retention, complaint handling and exceptional data maintenance require an operator with a backup; do not casually edit SQLite.

Local app email is disabled by default and the Windows launcher deliberately keeps it off. **Publishing setup** describes requirements but does not save configuration; edit `.env` privately and restart. `SMTP_HOST`, `MAIL_FROM`, valid TLS settings and any required credentials must be configured, and `EMAIL_DELIVERY_ENABLED=true` explicitly chosen outside the mail-off launcher. This task did not configure or test a real SMTP provider.

With email enabled, **Send / retry subscriber delivery** handles another bounded batch for a published edition. It is hidden when mail is disabled. Sent/in-flight/uncertain reservations are excluded. A transport disconnect can leave unknown acceptance; reconcile provider logs before changing a held claim. Never blindly retry it. [SMTP setup and operations](PRODUCTION_RUNBOOK.md#smtp-setup-and-consent-rehearsal).

## Safe local habits

- Keep the server and Ollama on loopback; no port forwarding or tunnel is required.
- Do not share `.env`, database files, backups, subscriber details or private drafts.
- Use [the manual testing guide](LOCAL_TESTING_GUIDE.md) and its separate fictional workspace for repeated publication checks.
- Back up before upgrades. A restart retains data but invalidates login sessions.
- If an error occurs, inspect the visible message, current saved state and [troubleshooting guide](TROUBLESHOOTING.md) before repeating a long action.
