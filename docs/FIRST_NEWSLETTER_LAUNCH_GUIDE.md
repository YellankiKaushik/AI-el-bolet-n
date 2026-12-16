# First real newsletter launch

The earlier manual export checklist is superseded by the authenticated dashboard publication workflow in [Daily Agent Operations](DAILY_AGENT_OPERATIONS.md) and [the publication guide](NEWSLETTER_PUBLISHING_GUIDE.md). Do not copy a database, run a manual export for a real draft, or place an unapproved edition in the portfolio catalog.

1. Start the private application with `tools/local_dashboard.ps1 -Action Start`, then open <http://localhost:8787/admin> and sign in.
2. Open the current draft under **Pending review**. Check every original source and factual concern. Edit/save or request a new AI revision if necessary; inspect the new saved revision from the beginning.
3. Submit the saved revision for review. You can approve it privately or choose **Approve and publish to my portfolio** to authorize a public release. The latter requires a second confirmation and the exact text `PUBLISH TO PORTFOLIO`.
4. After authorization, watch its release state in **Agent operations → Portfolio releases**. Inspect the linked GitHub PR if checks or required human repository approval block it. The worker reports success only after exact-SHA GitHub/Vercel verification and the public archive, permalink and sitemap respond successfully.

Nothing in this guide approves a real edition. Portfolio publication never activates Buttondown or sends subscriber email. Keep `VITE_BUTTONDOWN_USERNAME` unset until email signup is separately reviewed and configured.
