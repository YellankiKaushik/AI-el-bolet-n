# Workspace layout

The `AI Newsletter` workspace contains two independent active repositories. Folder identity was verified from Git, not inferred from its name. Open the application folder for its task; the workspace root itself is not a Git repository.

```text
AI Newsletter/
├── README.md
├── .gitignore
├── signal-daily/                 Primary editorial application; its own .git
│   ├── tests/                    Permanent Python regression tests
│   ├── tools/                    Export, demo and acceptance tools
│   ├── docs/                     Canonical engineering documentation
│   └── .tmp/                     Existing ignored private/demo workspaces; unchanged
├── portfolio/                    Existing Vite portfolio; its own .git
│   └── src/data/newsletters.json Approved public content only
├── testing/                      New disposable synthetic experiments
│   ├── README.md
│   └── .gitignore
└── reference/
    ├── README.md
    ├── rea-main/                 Preserved upstream source archive
    └── PRODUCTION_READINESS_REPORT.md  Original standalone historical snapshot
```

## Which folder to open

| Task | Open from workspace root | Repository / branch at cleanup |
|---|---|---|
| RSS, local Gemma, private drafts, editorial approval, export, Python tests or newsletter documentation | `signal-daily/` | [YellankiKaushik/AI-el-bolet-n](https://github.com/YellankiKaushik/AI-el-bolet-n), `main` |
| Existing portfolio pages, Vite frontend, `/newsletter` reader or public catalog | `portfolio/` | [YellankiKaushik/KAUSHIK](https://github.com/YellankiKaushik/KAUSHIK), `feat/signal-daily-newsletter` |
| New disposable screenshots/sample exports/experiments | `testing/` | No separate Git repository; only synthetic output belongs here |
| Inspect historical REA material or standalone readiness snapshot | `reference/` | Local reference storage; no application dependency or new repository |

The verified fetch/push remotes are `https://github.com/YellankiKaushik/AI-el-bolet-n.git` and `https://github.com/YellankiKaushik/KAUSHIK.git`, respectively. Both original active directories stay in place. Cleanup creates no deployment and changes no application branch.

## Safe local commands

From the workspace root, inspect each repository explicitly:

```powershell
git -C signal-daily status --short --branch
git -C signal-daily remote -v
git -C portfolio status --short --branch
git -C portfolio remote -v
```

For newsletter work, open `signal-daily/` and run:

```powershell
./Start-Local.ps1
```

The launcher uses the existing private configuration/data, binds to loopback, and forces email off. Use `http://localhost:8787/admin`; leave local Ollama private. If the application is already running, use that instance instead of starting a second one. To run permanent regressions from this repository, use the existing Python 3.11+ test environment:

```powershell
python -m unittest discover -s tests -v
```

For portfolio work, open `portfolio/` and use the already installed dependencies:

```powershell
npm run dev -- --host 127.0.0.1 --port 5177
```

The existing local Vite base is `/KAUSHIK/`, so use `http://127.0.0.1:5177/KAUSHIK/`. Build and type-check deliberately when needed:

```powershell
npm run build
./node_modules/.bin/tsc.cmd --noEmit -p tsconfig.app.json
```

No dependency reinstall is required for this organization task. Do not run `npm run deploy`, `vercel deploy`, push main or change aliases as part of cleanup. GitHub Actions capacity is unavailable; remote publication of the local documentation commit is a separate pending step.

## Testing and reference boundaries

Keep permanent `signal-daily/tests/` in the application repository. The existing portfolio acceptance harness remains `signal-daily/tools/portfolio_acceptance.cjs`; portfolio build/type/audit checks remain in its own workflow. The portfolio currently has no separate unit-test script/directory. Future permanent portfolio tests belong inside `portfolio/`.

Use `testing/` only for new synthetic/disposable output. Its README and ignore policy explain exclusions. Never copy real databases, credentials, tokens, browser authentication, subscribers or unpublished real newsletters there. Ignore protection prevents routine staging; it does not make sensitive output safe. Existing demo facilities deliberately continue to own their ignored `.tmp/` paths, credentials and databases. Do not relocate them or point a test at the real database.

REA is an extracted `rea-agents` 6.7.0 source archive from `morluto/rea`, not the Signal Daily implementation or portfolio dependency. No `.git` metadata was present; none was removed or invented. Historical instructions that show the old workspace-root REA path describe earlier observations. For current reference inspection use `reference/rea-main/`; building/registering REA is a separate task.

The standalone reference readiness report is preserved byte-for-byte. The [canonical readiness report](PRODUCTION_READINESS_REPORT.md) remains in `signal-daily/docs/`; its historical-note banner is the only textual difference from that standalone snapshot. Use the canonical copy for working relative documentation links. Existing historical inventories and private report-collection scripts remain unchanged as provenance.

## Common mistakes to avoid

- Do not initialize a combined Git repository at `AI Newsletter/`, merge the repositories or change either remote to match a folder name.
- Do not rename/move the two active application directories, `.git`, existing `.tmp` demos, real data or environment files.
- Do not use `git clean`, destructive resets, recursive deletion or force-push to tidy the workspace. Inspect changes before any future cleanup.
- Do not stage `reference/`, temporary output or private files into either application. Use explicit documentation paths for this local commit.
- Do not treat a fictional export, local publication or protected preview as a live production newsletter or live email service.

The verified move/preservation record is in [workspace cleanup report](WORKSPACE_CLEANUP_REPORT.md). Current portfolio release gates remain documented in [release readiness](PORTFOLIO_RELEASE_READINESS.md).
