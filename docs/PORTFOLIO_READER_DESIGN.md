# Portfolio-integrated reader

The newsletter is an independently hosted section of Kaushik Yellanki's portfolio. Its visual reference is the owner's [KAUSHIK repository at 593139c](https://github.com/YellankiKaushik/KAUSHIK/tree/593139c9764f08d6472931ed230ea5e9b96d7123), including `src/index.css`, `src/components/SignalDaily.css`, `SignalDaily.tsx`, `Navigation.tsx`, `SiteFooter.tsx`, `SiteFooter.css`, `ThemeProvider.tsx`, `src/theme.ts`, and the golden comet animation utilities. The live historical portfolio newsletter route was also inspected at desktop and phone sizes. No changes to KAUSHIK are required.

## Design and architecture

| Layer | Responsibility |
|---|---|
| `reader_ui.py` | Shared escaped templates for reader chrome, portfolio links, newsletter navigation, masthead, edition cards, archive, article, subscription panel, and status pages. |
| `static/design.css` | Portfolio appearance tokens, Geist/Manrope/Playfair Display font faces, responsive container and navigation, focus handling, actions, golden surfaces, footer and motion preferences. |
| `static/reader.css` | Shared reader-specific layouts: masthead, archive filters, latest-edition card, 46rem reading column, source attribution, context and status pages. |
| `static/theme.js` | Early theme initialization, persisted light/dark toggle, storage synchronization within the same origin, and accessible mobile navigation. |
| `static/comet.js` | Framework-free adaptation of the portfolio's bounded canvas simulation and renderer, controlled independently at the footer, paused when hidden or when reduced motion is requested. Not loaded in the private editor. |
| `static/style.css` and `static/app.js` | Private editorial layout and existing workflow behavior, visually aligned with the shared tokens. |
| `static/subscribe.js` | Python reader's existing same-origin subscription request and status feedback; not shipped to Pages. |
| `static/reader.js` | Static archive's client-side text and topic filters; no network requests. |
| `static/fonts/` | Exact three locally hosted portfolio WOFF2 files and their corresponding OFL notices. |
| `static/icons-LICENSE.txt` | ISC attribution for the original Lucide glyphs rendered by `reader_ui.py`. |

Python and the static builder both import the presentation module. The static builder only includes the explicit public asset allowlist; it does not include the private editor bundle or the local subscription script. The public settings, exact-edition exports, RSS, canonical paths, sitemap and manual Pages promotion workflow keep their existing boundaries. The deterministic builder also emits a versioned public-only `latest.json` summary for a prospective separate portfolio consumer. The release-check workflow now also syntax-checks the new scripts and builds and verifies an allowlisted artifact without deploying it.

The reader defaults to light mode and stores the same preference key as the portfolio. Browsers isolate storage for `kaaush.vercel.app` and `yellankikaushik.github.io`, so the theme does **not** automatically transfer from one host to another. This deliberately avoids cross-origin tracking, storage sharing and URL preference parameters. The portfolio's chatbot, analytics, tour, and custom MiniMe cursor are not reproduced in the newsletter; they are unrelated to reading or subscribing. The footer contains real portfolio section links and newsletter RSS/privacy links instead.

## Manual testing

Use a fictional workspace rather than the real editorial database:

```powershell
py -3 tools/demo.py --name portfolio-redesign-demo --port 8794
```

Open [the demo reader](http://127.0.0.1:8794/) or [its editor](http://127.0.0.1:8794/admin). The demo password is stored privately in `.tmp/portfolio-redesign-demo/credentials.json`. Email and model generation are disabled by the demo launcher. Test the theme, menu, source links, archive filters and saved drafts. Stop with Ctrl+C.

For the actual static Pages artifact, choose a new output directory so the deterministic builder never overwrites a previous build:

```powershell
py -3 tools/build_public.py --output .tmp/reader-preview/AI-el-bolet-n
py -3 tools/build_public.py --output .tmp/reader-preview/AI-el-bolet-n --verify
py -3 -m http.server 8796 --bind 127.0.0.1 --directory .tmp/reader-preview
```

Open [the static preview](http://127.0.0.1:8796/AI-el-bolet-n/). The project-site base path is intentional. That build only reads the allowlisted public exports, and does not alter the database, create a release, deploy anything or send email.

Optional Playwright tests use the installed maintainer dependencies, not runtime dependencies. Build an isolated test fixture with `py -3 tools/public_reader_fixture.py --name redesign-browser` then run `node tools/public_reader_browser.cjs .tmp/redesign-browser/site`. The static test never calls an external provider. Set `SIGNAL_AXE_PLAYWRIGHT=@axe-core/playwright` with the optional maintainer dependency installed to audit desktop and mobile pages in both themes. With the seeded demo running, `node tools/local_reader_browser.cjs portfolio-redesign-demo 8794` exercises the local reader and authenticated private workbench without publishing or sending.

For this machine's managed shell, the Windows Store Python shim may fail. The existing Python 3.11 installation at `C:\Users\YellankiKaushik\AppData\Local\Programs\Python\Python311\python.exe` can be used directly instead of `py -3`. The dependency overlay described in [the development handoff](DEVELOPMENT_HANDOFF.md) is for local test tooling only.

## Release verification

The historical acceptance suite must run against a new empty fictional `tools/demo.py` workspace with its own loopback port and ignored evidence directory. The acceptance client now supplies exact revision numbers for direct state transitions and verifies current accessible control names; never remove the revision gate to accommodate an old test. Run `node tools/acceptance_browser.cjs` and then `node tools/acceptance_browser.cjs --restart-check` with the same isolated workspace restarted between runs. The test harness requires Playwright and `@axe-core/playwright` and the existing `SIGNAL_ACCEPTANCE_BASE`, `SIGNAL_ACCEPTANCE_OUTPUT` and `SIGNAL_ACCEPTANCE_RUN_DIR` settings per its source.

Run `py -3 tools/consent_browser.py` with Playwright installed for a disposable-database browser journey. The test intercepts mail inside the process, uses only the reserved `example.org` address, and verifies confirmation token single use and unsubscribe POST; it never connects to SMTP or Buttondown.

For release, create a feature branch from reviewed `main` containing only the redesign and validation changes, not pending publication JSON files. Inspect the diff and run the full Python suite, lint, release audit, static build and verification. The normal review and merge remains mandatory, and the existing manually dispatched Pages workflow must receive `PUBLISH REVIEWED READER` only after the owner authorizes production promotion.
