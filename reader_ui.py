"""Shared, escaped presentation for the static and SQLite-backed readers.

The visual reference is KAUSHIK's public reader and site shell at 593139c.
This module performs no database access, network calls, or publishing actions.
"""

from html import escape

PORTFOLIO = "https://kaaush.vercel.app/"
FONT_ASSETS = (
    "fonts/geist-latin-variable.woff2",
    "fonts/manrope-latin-variable.woff2",
    "fonts/playfair-display-latin-700-normal.woff2",
    "fonts/geist-OFL.txt",
    "fonts/manrope-OFL.txt",
    "fonts/playfair-display-OFL.txt",
)
READER_ASSETS = (
    "design.css",
    "reader.css",
    "theme.js",
    "reader.js",
    "comet.js",
    "icons-LICENSE.txt",
    *FONT_ASSETS,
)


# Decorative Lucide glyphs from the portfolio's installed lucide-react package.
# The ISC attribution is distributed with the reader assets.
ICONS = {
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "newspaper": '<path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2M18 14h-8M15 18h-5M10 6h8v4h-8V6Z"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
    "mail": '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
    "radio": '<path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5M19.1 4.9C23 8.8 23 15.1 19.1 19"/><circle cx="12" cy="12" r="2"/>',
}


def icon(name, size=18):
    return f'<svg aria-hidden="true" focusable="false" class="reader-icon" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>'


def esc(value):
    return escape(str(value or ""), quote=True)


def assets(prefix, *, editor=False, dynamic=False):
    styles = ("design.css", "style.css") if editor else ("design.css", "reader.css")
    links = "".join(f'<link rel="stylesheet" href="{prefix}{name}">' for name in styles)
    script = f'<script src="{prefix}theme.js"></script>'
    preload = f'<link rel="preload" href="{prefix}{FONT_ASSETS[0]}" as="font" type="font/woff2" crossorigin>'
    deferred = (
        ("app.js",)
        if editor
        else ("subscribe.js", "comet.js")
        if dynamic
        else ("reader.js", "comet.js")
    )
    return (
        '<meta name="theme-color" content="#FFFFFF">'
        + script
        + preload
        + links
        + "".join(f'<script src="{prefix}{name}" defer></script>' for name in deferred)
    )


def header(home, archive, subscribe=None, active="", *, editor=False):
    reader_links = [("Home", home), ("Archive", archive)]
    if subscribe:
        reader_links.append(("Subscribe", subscribe))
    links = [
        (label, PORTFOLIO + "#" + section)
        for label, section in (
            ("Home", "home"),
            ("Experience", "experience"),
            ("Skills", "skills"),
            ("Projects", "projects"),
            ("Events", "community"),
            ("Education", "education"),
            ("Certificates", "certifications"),
            ("Achievements", "achievements"),
            ("Contact", "contact"),
        )
    ]
    if editor:
        links = [("View site", home), ("Archive", archive), ("Editor", "/admin")]
    current = ' aria-current="page"'
    nav = "".join(
        f'<li><a href="{esc(url)}"{current if editor and active == label else ""}>{label}</a></li>'
        for label, url in links
    )
    local_nav = "".join(
        f'<a class="text-link" href="{esc(url)}"{current if active == label else ""}>{label}</a>'
        for label, url in reader_links
    )
    reading = " reader-navigation-reading" if active == "Edition" else ""
    secondary = (
        ""
        if editor
        else f'''<nav class="wrap reader-navigation{reading}" aria-label="Newsletter navigation"><a class="text-link" href="{PORTFOLIO}">← Back to Portfolio</a><div class="reader-links">{local_nav}</div></nav>'''
    )
    canvas = (
        ""
        if editor
        else '<canvas class="golden-comet-background" aria-hidden="true" width="1" height="1"></canvas>'
    )
    return f'''{canvas}<header class="site-header">
      <a class="skip-link" href="#main-content">Skip to content</a>
      <nav class="wrap site-nav" aria-label="Main navigation">
        <a class="brand" href="{PORTFOLIO}#home"><span class="monogram">KY</span> <span class="brand-name">Kaushik Yellanki</span></a>
        <ul class="nav-links golden-surface">{nav}</ul>
        <details class="nav-menu"><summary class="menu-trigger golden-surface">{icon("menu")} Menu</summary><ul class="menu-list">{nav}</ul></details>
        <div class="nav-utilities">
          <button class="theme-trigger golden-surface" type="button" role="switch" aria-label="Dark mode" aria-checked="false" hidden><span class="moon">{icon("moon")}</span><span class="sun">{icon("sun")}</span></button>
          <a class="pub-link golden-surface" href="{esc(home)}" aria-label="Signal Daily"{current if active == "Home" else ""}>{icon("newspaper", 16)}<span>Signal Daily</span></a>
        </div>
      </nav>
    </header>{secondary}'''


def footer(home, archive, feed, subscribe=None, privacy=None, *, editor=False):
    groups = [
        (
            "Explore",
            [
                ("Engineering Projects", PORTFOLIO + "projects"),
                ("Professional Experience", PORTFOLIO + "experience"),
                ("Skills & Expertise", PORTFOLIO + "#skills"),
                ("Achievements", PORTFOLIO + "#achievements"),
            ],
        ),
        (
            "Community",
            [
                ("Technology Events", PORTFOLIO + "events"),
                ("Challenges & Participation", PORTFOLIO + "experience/challenge-participation"),
                ("Technical Writing", PORTFOLIO + "writing"),
                ("Signal Daily", home),
            ],
        ),
        (
            "Professional",
            [
                ("Education", PORTFOLIO + "#education"),
                ("Certifications", PORTFOLIO + "#certifications"),
                ("Get in Touch", PORTFOLIO + "#contact"),
            ],
        ),
        (
            "Connect",
            [
                ("GitHub", "https://github.com/YellankiKaushik"),
                ("LinkedIn", "https://www.linkedin.com/in/yellankikaushik/"),
                ("Medium", "https://medium.com/@kaushikyellanki"),
                ("Dev.to", "https://dev.to/kaushikyellanki"),
            ],
        ),
    ]
    utilities = [("Edition archive", archive), ("RSS feed", feed)]
    if subscribe:
        utilities.append(("Subscribe", subscribe))
    if privacy:
        utilities.append(("Privacy", privacy))
    if editor:
        utilities.append(("Editor login", "/admin"))
    utility_links = "".join(
        f'<a class="text-link" href="{esc(url)}">{label}</a>' for label, url in utilities
    )
    columns = "".join(
        f'<div><h2 class="record-title">{title}</h2><ul>'
        + "".join(
            f'<li><a class="text-link" href="{esc(url)}">{label}</a></li>' for label, url in links
        )
        + "</ul></div>"
        for title, links in groups
    )
    return f'''<footer class="site-footer"><div class="wrap site-footer-content">
      <div class="site-footer-main"><div class="site-footer-brand">
        <a class="site-footer-wordmark" href="{PORTFOLIO}#home">KAUSHIK<span>.</span></a>
        <p class="copy">AI Software Engineer · Building, experimenting and continuously learning.</p>
      </div><nav class="site-footer-nav" aria-label="Footer navigation">{columns}</nav></div>
      <div class="site-footer-bottom"><p class="meta">Signal Daily · By Kaushik Yellanki</p>
        <div class="site-footer-actions">{utility_links}<button class="text-link" type="button" id="comet-control" hidden>Pause comet animation</button><a class="text-link" href="#main-content">Back to top ↑</a></div></div>
    </div></footer>'''


def subscribe_panel(content):
    return f'<aside class="signal-subscribe" id="subscribe" aria-labelledby="subscribe-heading">{icon("mail", 20)}<h2 class="professional-heading" id="subscribe-heading">Get Signal Daily by email</h2>{content}</aside>'


def empty(title, message):
    return f'<div class="signal-empty" role="status">{icon("newspaper", 24)}<div><h3 class="professional-heading">{esc(title)}</h3><p class="copy">{esc(message)}</p></div></div>'


def card(record, link, featured=False):
    date = record.get("published_at") or record.get("created_at", "")
    intro = record.get("intro", "")
    if len(intro) > 240:
        intro = intro[:237].rsplit(" ", 1)[0] + "…"
    classes = "edition-card edition-latest" if featured else "edition-card"
    label = '<p class="eyebrow">Latest edition</p>' if featured else ""
    return f'''<a class="{classes} issue-card golden-surface" data-edition data-topic="{esc(record.get("topic", "AI"))}" href="{esc(link)}">
      {label}<p class="signal-edition-meta"><span>{esc(record.get("topic", "AI"))}</span><time datetime="{esc(date)}">{esc(date[:10])}</time></p>
      <h3 class="professional-heading">{esc(record["title"])}</h3>
      <p class="copy">{esc(intro)}</p><span class="text-link">Read edition →</span>
    </a>'''


def homepage(records, archive, subscription, make_card):
    cards = "".join(make_card(record, index == 0) for index, record in enumerate(records[:7]))
    if not cards:
        cards = empty(
            "The first edition is on its way.",
            "Published briefings will appear here once they have been reviewed and approved.",
        )
    return f'''<main class="wrap signal-daily" id="main-content">
      <section class="signal-masthead">
        <header><p class="eyebrow">{icon("radio", 19)}AI Newsletter</p><h1 class="professional-heading">Signal Daily</h1>
          <p class="copy">A briefing on AI, reviewed by a human and linked to original sources.</p>
          <div class="actions"><a class="action golden-surface" href="{esc(archive)}">Browse editions →</a></div>
        </header>{subscribe_panel(subscription)}
      </section>
      <section class="signal-archive" aria-labelledby="edition-title">
        <div class="section-heading"><h2 class="section-title" id="edition-title">Edition archive</h2></div>
        <div class="edition-list">{cards}</div>
        <div class="actions archive-pagination"><a class="quiet-action golden-surface" href="{esc(archive)}">All editions →</a></div>
      </section>
    </main>'''


def archive_page(cards, filters, pagination="", status=""):
    return f"""<main id="main-content" class="wrap signal-daily">
      <header class="archive-heading"><p class="eyebrow">Signal Daily</p>
      <h1 class="page-title professional-heading">Edition archive</h1><p class="copy">Every published edition, available to everyone.</p></header>
      {filters}{status}<div class="edition-list" id="archive-grid">{cards}</div>{pagination}
    </main>"""


def article_page(record, archive, subscription, *, new_tab=False):
    stories = []
    for item in record["items"]:
        published = item.get("published_at", "")
        updated = item.get("updated_at", "")
        note = (
            "Source publication date: " + published
            if published
            else "Source publication date not supplied"
        )
        if updated and updated != published:
            note += " · Source updated: " + updated
        target = ' target="_blank"' if new_tab else ""
        stories.append(f'''<section class="signal-story">
          <h2 class="professional-heading professional-subheading">{esc(item["headline"])}</h2>
          <p class="signal-story-copy">{esc(item["summary"])}</p>
          <div class="signal-context"><strong>Why it matters</strong><p>{esc(item.get("why", ""))}</p></div>
          <div class="signal-source"><a class="text-link" href="{esc(item["url"])}"{target} rel="noopener noreferrer">Explore the original source: {esc(item["source"])} ↗</a>
            <p class="meta">{esc(note)}</p></div>
        </section>''')
    published = record.get("published_at") or ""
    return f'''<main id="main-content" class="wrap signal-daily signal-reading">
      <article class="reading-width signal-article"><header class="signal-article-heading">
        <p class="eyebrow">Signal Daily</p><h1 class="page-title professional-heading">{esc(record["title"])}</h1>
        <p class="signal-edition-meta"><span>{esc(record.get("topic"))}</span><time datetime="{esc(published)}">{esc(published[:10])}</time></p>
        <p class="signal-intro">{esc(record["intro"])}</p>
      </header>{"".join(stories)}
      <section class="signal-closing"><h2 class="professional-heading professional-subheading">The takeaway</h2><p>{esc(record["closing"])}</p></section></article>
      <div class="reading-width signal-footer"><a class="text-link" href="{esc(archive)}">← Signal Daily archive</a></div>
      {subscribe_panel(subscription)}
    </main>'''


def simple_page(title, body):
    return f'<main id="main-content" class="wrap signal-daily signal-simple"><section class="signal-missing"><p class="eyebrow">Signal Daily</p><h1 class="page-title professional-heading">{esc(title)}</h1>{body}</section></main>'
