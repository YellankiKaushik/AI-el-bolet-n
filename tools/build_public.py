"""Deterministically render and verify a public-only GitHub Pages artifact."""

import argparse
import json
import re
import sys
from email.utils import format_datetime
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.public_editions import ROOT, read_editions, scan_public, timestamp
from validation import TOPICS

BASE = "/AI-el-bolet-n/"
ORIGIN = "https://yellankikaushik.github.io"
SITE = ORIGIN + BASE
CONTENT = ROOT / "public_content"


def settings(directory):
    file = directory / "settings.json"
    if file.is_symlink() or not file.is_file() or file.stat().st_size > 4096:
        raise ValueError("Public settings file is missing or unsafe")
    config = json.loads(file.read_text(encoding="utf-8"))
    if (
        not isinstance(config, dict)
        or set(config) != {"signup_enabled", "buttondown_username"}
        or type(config["signup_enabled"]) is not bool
    ):
        raise ValueError("Unexpected public settings")
    username = config["buttondown_username"]
    if username is not None and (
        not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", username)
    ):
        raise ValueError("Invalid public Buttondown username")
    if config["signup_enabled"] and not username:
        raise ValueError("Signup requires an owner-verified free Buttondown account")
    return username if config["signup_enabled"] else None


def layout(
    title,
    body,
    path,
    description="Independent AI news, distilled with care.",
    *,
    article=False,
    noindex=False,
    username=None,
):
    canonical = SITE + path
    meta = (
        ""
        if noindex
        else f'<link rel="canonical" href="{escape(canonical)}"><meta property="og:url" content="{escape(canonical)}">'
    )
    form_action = "https://buttondown.com" if username else "'none'"
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | Signal Daily</title><meta name="description" content="{escape(description)}">
<meta name="robots" content="{"noindex,follow" if noindex else "index,follow"}">{meta}
<meta property="og:title" content="{escape(title)} | Signal Daily"><meta property="og:description" content="{escape(description)}"><meta property="og:type" content="{"article" if article else "website"}">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action {form_action}">
<link rel="alternate" type="application/rss+xml" title="Signal Daily" href="{BASE}feed.xml"><link rel="stylesheet" href="{BASE}assets/style.css"><link rel="stylesheet" href="{BASE}assets/reader.css"></head>
<body><a class="skip-link" href="#main-content">Skip to content</a><header class="topbar"><div class="topbar-inner"><a class="wordmark" href="{BASE}">SIGNAL<span class="logo-dot">✳</span> DAILY</a><nav aria-label="Main navigation"><a href="{BASE}">Home</a><a href="{BASE}archive/">Archive</a><a class="nav-cta" href="{BASE}subscribe/">Subscribe</a></nav></div></header>
{body}
<footer class="footer"><div class="footer-inner"><div><strong>SIGNAL<span class="logo-dot">✳</span> DAILY</strong><p>Independent AI reporting, distilled with care.</p></div><p>AI drafts. Human approves. Source links always.</p><span><a href="{BASE}feed.xml">RSS feed</a> · <a href="{BASE}privacy/">Privacy</a></span></div></footer><script src="{BASE}assets/reader.js" defer></script></body></html>\n'''


def card(record, featured=False):
    excerpt = record["intro"]
    if len(excerpt) > 160:
        excerpt = excerpt[:157].rsplit(" ", 1)[0] + "…"
    css = "feature-card" if featured else "issue-card"
    return f'''<a class="{css}" data-edition data-topic="{escape(record["topic"])}" href="{BASE}issue/{record["slug"]}/"><div class="eyebrow">{escape(record["topic"])} <span>·</span> <time datetime="{escape(record["published_at"])}">{record["published_at"][:10]}</time></div><h3>{escape(record["title"])}</h3><p>{escape(excerpt)}</p><span class="text-link">Read the issue ↗</span></a>'''


def subscribe(username):
    if not username:
        return f'<p class="muted">Email subscriptions are not open yet. <a class="text-link" href="{BASE}feed.xml">Follow the RSS feed ↗</a> or browse the archive.</p>'
    return f'''<form class="subscribe-form" action="https://buttondown.com/api/emails/embed-subscribe/{username}" method="post"><label for="subscribe-email">Email address</label><input id="subscribe-email" name="email" type="email" autocomplete="email" required maxlength="254" placeholder="you@example.com" aria-describedby="subscribe-note"><input type="hidden" name="embed" value="1"><button type="submit">Subscribe ↗</button></form><p id="subscribe-note">Buttondown handles your email and will show the signup result. Confirm the link in your inbox before receiving newsletters. You can unsubscribe from any edition. <a href="{BASE}privacy/">Privacy details</a>.</p>'''


def home(records, username):
    latest = (
        card(records[0], True)
        if records
        else '<div class="feature-card empty"><h3>The first edition is on its way.</h3><p>Every edition is reviewed by a human before publication.</p></div>'
    )
    others = (
        "".join(card(r) for r in records[1:7])
        or '<p class="muted">Published editions will appear here.</p>'
    )
    body = f'''<main id="main-content"><section class="hero wrap"><div class="hero-copy"><div class="edition-label"><span class="live-dot"></span> INDEPENDENT AI NEWSLETTER <span class="separator">/</span> HUMAN-EDITED</div><h1>Make sense of<br><em>what's next.</em></h1><p class="hero-subtitle">AI moves fast. We find the signal, explain what changed, and show you why it matters. An essential briefing for curious builders.</p><p><a class="btn btn-dark" href="{BASE}archive/">Browse editions ↗</a> <a class="text-link" href="{BASE}subscribe/">Subscribe</a></p><div class="assurance">Free to read · Original source links · Human reviewed</div></div><div class="hero-art" aria-hidden="true"><div class="orbit orbit-one"></div><div class="orbit orbit-two"></div><div class="orbit orbit-three"></div><div class="orbit-cross">✳</div><div class="art-label art-label-top">RESEARCH / TOOLS / MODELS</div><div class="art-label art-label-bottom">LESS NOISE<br>MORE SIGNAL.</div></div></section>
<section class="ticker"><div class="ticker-inner"><span>THE EDITOR'S PROMISE</span><strong>Facts before hype.</strong><strong>Context over clicks.</strong><strong>Readers first.</strong></div></section><section class="wrap stories-section"><div class="section-heading"><h2>Fresh from the feed<span class="pink">.</span></h2><a class="text-link" href="{BASE}archive/">All editions ↗</a></div><div class="featured-layout">{latest}<aside class="how-it-works"><h3>A better way to stay ahead.</h3><p>We collect trustworthy sources, draft with local AI, and review every edition before publication.</p></aside></div></section><section class="wrap archive-preview"><div class="section-heading"><h2>Previously on Signal<span class="pink">.</span></h2></div><div class="issues-grid">{others}</div></section><section class="bottom-cta wrap"><h2>Stay curious.<br><em>Stay informed.</em></h2><p>Read the latest edition online or follow our newsletter.</p><a class="btn btn-dark" href="{BASE}subscribe/">Subscription options</a></section></main>'''
    return layout("The AI briefing without the noise", body, "", username=username)


def archive(records, username):
    options = "".join(f'<option value="{topic}">{topic}</option>' for topic in TOPICS)
    cards = "".join(card(r) for r in records)
    body = f'''<main id="main-content" class="wrap page-content reader-page"><h1 class="page-title">The archive<span class="pink">.</span></h1><p class="page-lead">Every published edition, available to everyone.</p><div class="search-line" role="search" aria-label="Filter newsletter archive"><div><label for="archive-query">Search editions</label><input id="archive-query" type="search" maxlength="120" placeholder="Search editions…"></div><div><label for="archive-topic">Topic</label><select id="archive-topic"><option value="">All topics</option>{options}</select></div><button type="button" id="archive-clear" class="btn btn-outline">Clear filters</button></div><p id="archive-status" role="status" aria-live="polite">{len(records)} published editions</p><h2 class="sr-only">Published editions</h2><div class="issues-grid" id="archive-grid">{cards}</div><p id="archive-empty"{" hidden" if records else ""}>No published editions match yet. Try clearing the filters or check back for a new edition.</p><noscript><p>Search requires JavaScript; all published editions are listed above.</p></noscript></main>'''
    return layout("Archive", body, "archive/", username=username)


def issue(record, username):
    stories = []
    for item in record["items"]:
        note = (
            "Published: " + item["published_at"]
            if item["published_at"]
            else "Publication date not supplied by source"
        )
        if item["updated_at"] and item["updated_at"] != item["published_at"]:
            note += " · Updated: " + item["updated_at"]
        stories.append(
            f'''<section class="issue-story"><div class="story-number">{escape(item["source"])}</div><h2>{escape(item["headline"])}</h2><p>{escape(item["summary"])}</p><p class="source-date">{escape(note)}</p><div class="why-box"><span>WHY IT MATTERS</span><p>{escape(item["why"])}</p></div><a class="source-link" href="{escape(item["url"])}" rel="noopener noreferrer">Explore the original source ↗</a></section>'''
        )
    body = f'''<main id="main-content" class="wrap issue-layout"><article><a class="back-link" href="{BASE}archive/">← All editions</a><div class="eyebrow">SIGNAL DAILY / <time datetime="{escape(record["published_at"])}">{record["published_at"][:10]}</time> / {escape(record["topic"])}</div><h1 class="issue-headline">{escape(record["title"])}</h1><p class="issue-intro">{escape(record["intro"])}</p><div class="issue-rule">THE STORIES</div>{"".join(stories)}<div class="closing-note"><h2>The takeaway</h2><p>{escape(record["closing"])}</p></div></article><aside class="issue-aside"><div class="sticky-signup"><h2>Keep reading.</h2><p>Useful AI updates, published after human review.</p><a class="text-link" href="{BASE}subscribe/">Subscription options ↗</a><p><a href="{BASE}archive/">Browse all editions</a></p></div></aside></main>'''
    return layout(
        record["title"],
        body,
        f"issue/{record['slug']}/",
        record["intro"][:250],
        article=True,
        username=username,
    )


def simple(title, body, path, username, noindex=False):
    return layout(
        title,
        f'<main id="main-content" class="wrap page-content reader-page"><h1 class="page-title">{escape(title)}<span class="pink">.</span></h1>{body}</main>',
        path,
        username=username,
        noindex=noindex,
    )


def render(directory=CONTENT):
    directory = Path(directory)
    if directory.is_symlink() or set(p.name for p in directory.iterdir()) != {
        "settings.json",
        "editions",
    }:
        raise ValueError("Unexpected entry in public content root")
    records, username = read_editions(directory / "editions"), settings(directory)
    urls = [SITE, SITE + "archive/", SITE + "subscribe/", SITE + "privacy/"]
    rss = []
    files = {
        "index.html": home(records, username),
        "archive/index.html": archive(records, username),
        "subscribe/index.html": simple(
            "Subscribe",
            f'<p class="page-lead">Get human-reviewed AI updates in your inbox.</p>{subscribe(username)}',
            "subscribe/",
            username,
        ),
        "privacy/index.html": simple(
            "Privacy",
            '<p>This static reader does not maintain a subscriber database or use analytics. GitHub Pages hosts the site and may record visit information for security. <a href="https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement">GitHub privacy statement</a>.</p><p>If subscriptions are enabled, your email is submitted directly to Buttondown. The provider manages confirmation and unsubscribe. <a href="https://buttondown.com/privacy">Buttondown privacy policy</a>. This website never receives your email address.</p>',
            "privacy/",
            username,
        ),
        "404.html": simple(
            "Edition not found",
            f'<p>The requested page may have moved or may not be published yet.</p><p><a class="btn btn-dark" href="{BASE}archive/">Browse the archive</a> <a href="{BASE}">Return home</a></p>',
            "404.html",
            username,
            noindex=True,
        ),
        ".nojekyll": "",
        "robots.txt": f"User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n",
    }
    for record in records:
        path = f"issue/{record['slug']}/"
        link = SITE + path
        urls.append(link)
        files[path + "index.html"] = issue(record, username)
        rss.append(
            f'<item><title>{escape(record["title"])}</title><link>{escape(link)}</link><guid isPermaLink="true">{escape(link)}</guid><description>{escape(record["intro"])}</description><pubDate>{format_datetime(timestamp(record["published_at"]))}</pubDate></item>'
        )
    files["sitemap.xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{escape(url)}</loc></url>" for url in urls)
        + "</urlset>\n"
    )
    files["feed.xml"] = (
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Signal Daily</title><link>{SITE}</link><description>Independent AI news, human reviewed.</description>{"".join(rss)}</channel></rss>\n'
    )
    result = {name: data.encode("utf-8") for name, data in files.items()}
    for name, source in {
        "style.css": "static/style.css",
        "reader.css": "static/reader.css",
        "reader.js": "static/reader.js",
    }.items():
        result["assets/" + name] = (ROOT / source).read_text(encoding="utf-8").encode("utf-8")
    for data in result.values():
        scan_public(data)
    return result


def verify(output, expected):
    output = Path(output)
    if not output.is_dir() or output.is_symlink():
        raise ValueError("Artifact must be a real directory")
    actual = set()
    directories = {
        parent.as_posix()
        for name in expected
        for parent in Path(name).parents
        if parent != Path(".")
    }
    for path in output.rglob("*"):
        if path.is_symlink():
            raise ValueError("Symlinks are not allowed in the public artifact")
        name = path.relative_to(output).as_posix()
        if path.is_dir():
            if name not in directories:
                raise ValueError("Unexpected public artifact directory")
        elif path.is_file():
            actual.add(name)
            if (
                name not in expected
                or path.stat().st_nlink != 1
                or path.stat().st_size != len(expected[name])
                or path.read_bytes() != expected[name]
            ):
                raise ValueError("Unexpected or modified public artifact file")
        else:
            raise ValueError("Unexpected public artifact entry")
    if actual != set(expected):
        raise ValueError("Public artifact files are missing")
    if sum(map(len, expected.values())) > 100_000_000:
        raise ValueError("Public artifact exceeds the conservative 100 MB limit")
    return len(actual)


def build(output, expected):
    output = Path(output)
    if output.is_symlink() or (output.exists() and (not output.is_dir() or any(output.iterdir()))):
        raise ValueError("Build output must be a fresh or empty directory; no files are deleted")
    output.mkdir(parents=True, exist_ok=True)
    for name, data in expected.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(data)
    return verify(output, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    expected = render()
    count = verify(args.output, expected) if args.verify else build(args.output, expected)
    print(
        f"Verified {count} allowlisted static files; no database, editor, or private draft artifacts."
    )


if __name__ == "__main__":
    main()
