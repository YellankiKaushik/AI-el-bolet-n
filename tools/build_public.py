"""Deterministically render and verify a public-only GitHub Pages artifact."""

import argparse
import json
import re
import sys
from email.utils import format_datetime
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.public_editions import ROOT, public_bytes, read_editions, scan_public, timestamp
from validation import TOPICS
import reader_ui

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
    active = {"": "Home", "archive/": "Archive", "subscribe/": "Subscribe"}.get(
        path, "Edition" if article else ""
    )
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} | Signal Daily</title><meta name="description" content="{escape(description)}">
<meta name="robots" content="{"noindex,follow" if noindex else "index,follow"}">{meta}
<meta property="og:title" content="{escape(title)} | Signal Daily"><meta property="og:description" content="{escape(description)}"><meta property="og:type" content="{"article" if article else "website"}">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action {form_action}">
<link rel="alternate" type="application/rss+xml" title="Signal Daily" href="{BASE}feed.xml">{reader_ui.assets(BASE + "assets/")}</head>
<body>{reader_ui.header(BASE, BASE + "archive/", BASE + "subscribe/", active)}
{body}
{reader_ui.footer(BASE, BASE + "archive/", BASE + "feed.xml", BASE + "subscribe/", BASE + "privacy/")}</body></html>\n'''


def card(record, featured=False):
    return reader_ui.card(record, BASE + "issue/" + record["slug"] + "/", featured)


def subscribe(username):
    if not username:
        return f'<p class="copy">Email subscriptions are not open yet. <a class="inline-link" href="{BASE}feed.xml">Follow the RSS feed</a> or browse the archive.</p>'
    return f'''<form class="subscribe-form" action="https://buttondown.com/api/emails/embed-subscribe/{username}" method="post"><label for="subscribe-email">Email address</label><input id="subscribe-email" name="email" type="email" autocomplete="email" required maxlength="254" placeholder="you@example.com" aria-describedby="subscribe-note"><input type="hidden" name="embed" value="1"><button class="action golden-surface" type="submit">Subscribe →</button></form><p class="meta" id="subscribe-note">Buttondown handles your email and will show the signup result. Confirm the link in your inbox before receiving newsletters. You can unsubscribe from any edition. <a class="inline-link" href="{BASE}privacy/">Privacy details</a>.</p>'''


def home(records, username):
    body = reader_ui.homepage(records, BASE + "archive/", subscribe(username), card)
    return layout("The AI briefing without the noise", body, "", username=username)


def archive(records, username):
    options = "".join(f'<option value="{topic}">{topic}</option>' for topic in TOPICS)
    cards = "".join(card(r) for r in records)
    filters = f"""<div class="signal-filters" role="search" aria-label="Filter newsletter archive">
      <label for="archive-query">Search editions<input id="archive-query" type="search" maxlength="120" placeholder="Search editions"></label>
      <label for="archive-topic">Topic<select id="archive-topic"><option value="">All topics</option>{options}</select></label>
      <button type="button" id="archive-clear" class="quiet-action golden-surface">Clear filters</button>
    </div>"""
    status = f'<p id="archive-status" class="meta" role="status" aria-live="polite">{len(records)} published editions</p>'
    empty = f'<div id="archive-empty"{" hidden" if records else ""}>{reader_ui.empty("No matching editions" if records else "No published editions yet", "Try clearing the filters or check back for a new edition.")}</div>'
    body = reader_ui.archive_page(
        cards,
        filters,
        empty
        + '<noscript><p class="copy">Search requires JavaScript; all published editions are listed above.</p></noscript>',
        status,
    )
    return layout("Archive", body, "archive/", username=username)


def issue(record, username):
    body = reader_ui.article_page(record, BASE + "archive/", subscribe(username))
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
        title, reader_ui.simple_page(title, body), path, username=username, noindex=noindex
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
            f'<p class="copy">Get human-reviewed AI updates in your inbox.</p>{subscribe(username)}',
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
            f'<p>The requested page may have moved or may not be published yet.</p><p><a class="action golden-surface" href="{BASE}archive/">Browse the archive</a> <a href="{BASE}">Return home</a></p>',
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
    # Small, versioned, public-only summary for the separate portfolio.
    # The consumer derives the edition URL from the validated slug and known site.
    latest = (
        {key: records[0][key] for key in ("title", "topic", "intro", "published_at", "slug")}
        if records
        else None
    )
    result["latest.json"] = public_bytes({"schema_version": 1, "edition": latest})
    for name in reader_ui.READER_ASSETS:
        result["assets/" + name] = (ROOT / "static" / name).read_bytes()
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
