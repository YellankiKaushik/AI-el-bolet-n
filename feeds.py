"""Fetch concise headlines and descriptions from configured RSS/Atom sources."""

import gzip
import html
import io
import os
import re
import time
import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from itertools import zip_longest
from urllib.parse import urlparse, urlunparse
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser

# parse_feed applies UTF-8, size and DTD guards before parsing.
from xml.etree import ElementTree as ET  # nosec B405
from email.utils import parsedate_to_datetime
from validation import canonical_url, is_arxiv_preprint, valid_url

MAX_FEED_BYTES = 1_500_000
MAX_ARTICLE_BYTES = 512_000
MAX_ROBOTS_BYTES = 64_000
MAX_ARTICLE_CHARS = 1200
ARTICLE_USER_AGENT = "SignalDaily/1.0 (+RSS reader; editorial summaries)"
ARTICLE_INJECTION_RE = re.compile(
    r"ignore (?:all )?(?:previous|prior) instructions|reveal (?:the )?(?:system prompt|secrets)|"
    r"disregard (?:the )?(?:system|developer) message|you are now the system",
    re.IGNORECASE,
)

DEFAULT_FEEDS = {
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "MIT Technology Review": "https://www.technologyreview.com/topic/artificial-intelligence/feed/",
    "arXiv AI": "https://rss.arxiv.org/rss/cs.AI",
    "The Verge AI": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
}


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


class ArticleText(HTMLParser):
    """Extract a bounded visible excerpt and explicit publication metadata from public HTML."""

    SKIP_TAGS = {
        "script",
        "style",
        "noscript",
        "svg",
        "iframe",
        "nav",
        "header",
        "footer",
        "aside",
        "form",
        "button",
        "template",
    }
    CONTENT_TAGS = {"article", "main"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.content_depth = 0
        self.body_parts = []
        self.content_parts = []
        self.published_at = ""
        self.updated_at = ""
        self.submitted_at = ""

    def handle_starttag(self, tag, attrs):
        tag = tag.casefold()
        attrs = {str(key).casefold(): value or "" for key, value in attrs}
        if tag in self.SKIP_TAGS:
            self.skip_depth += 1
            return
        if tag in self.CONTENT_TAGS:
            self.content_depth += 1
        metadata = " ".join(
            attrs.get(key, "") for key in ("property", "name", "itemprop")
        ).casefold()
        value = attrs.get("content") or (attrs.get("datetime") if tag == "time" else "")
        if value:
            if any(
                name in metadata
                for name in ("article:published_time", "datepublished", "date published")
            ):
                self.published_at = self.published_at or value.strip()
            elif any(
                name in metadata
                for name in (
                    "article:modified_time",
                    "datemodified",
                    "date modified",
                    "last-modified",
                )
            ):
                self.updated_at = self.updated_at or value.strip()

    def handle_endtag(self, tag):
        tag = tag.casefold()
        if tag in self.SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        elif tag in self.CONTENT_TAGS and self.content_depth:
            self.content_depth -= 1

    def handle_data(self, data):
        if self.skip_depth:
            return
        value = re.sub(r"\s+", " ", data).strip()
        if not value:
            return
        if not self.submitted_at:
            submission = re.match(r"\[Submitted on (\d{1,2} [A-Za-z]{3} \d{4})\b", value)
            if submission:
                try:
                    self.submitted_at = (
                        datetime.strptime(submission.group(1), "%d %b %Y").date().isoformat()
                    )
                except ValueError:
                    pass
        self.body_parts.append(value)
        if self.content_depth:
            self.content_parts.append(value)

    def excerpt(self):
        content = " ".join(self.content_parts)
        if len(content) < 120:
            content = " ".join(self.body_parts)
        return clean(content, MAX_ARTICLE_CHARS)


def clean(raw, limit=500):
    p = Text()
    p.feed(raw or "")
    text = html.unescape(" ".join(p.parts))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def local_name(tag):
    return tag.split("}", 1)[-1].casefold()


def field(node, field_names):
    names = {name.casefold() for name in field_names}
    if "link" in field_names:
        for child in node:
            if (
                local_name(child.tag) == "link"
                and child.attrib.get("rel", "alternate").casefold() == "alternate"
            ):
                return child.attrib.get("href") or "".join(child.itertext()).strip()
    for child in node:
        if local_name(child.tag) in names:
            if local_name(child.tag) == "link" and child.attrib.get("href"):
                return child.attrib["href"]
            return "".join(child.itertext()).strip()
    return ""


def normalize_date(value):
    value = str(value or "").strip()[:100]
    if not value:
        return ""
    try:
        if "," in value or "GMT" in value.upper():
            parsed = parsedate_to_datetime(value)
        else:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.isoformat(timespec="seconds")
    except (ValueError, TypeError, OverflowError):
        return "invalid"


def parse_feed(xml_data, source, feed_url=""):
    if (
        len(xml_data) > MAX_FEED_BYTES
        or b"<!DOCTYPE" in xml_data.upper()
        or b"<!ENTITY" in xml_data.upper()
    ):
        raise ValueError("Unsafe or oversized feed XML")
    # Reject alternate-encoding/NUL tricks before the stdlib XML parser sees any declarations.
    decoded = xml_data.decode("utf-8-sig")
    if "\x00" in decoded or "<!doctype" in decoded.lower() or "<!entity" in decoded.lower():
        raise ValueError("Only UTF-8 feeds without DTD/entity declarations are supported")
    # Bounded UTF-8 input; DTD/entities rejected above, including NUL/encoding tricks.
    root = ET.fromstring(decoded)  # nosec B314
    records = []
    for el in root.iter():
        if local_name(el.tag) not in ("item", "entry"):
            continue
        title = clean(field(el, {"title"}), 220)
        link = field(el, {"link"})
        desc = clean(field(el, {"description", "summary", "content"}), 640)
        # Atom commonly places <updated> before <published>; prefer the original publication date.
        published_at = normalize_date(field(el, {"pubdate", "published", "published_at", "date"}))
        updated_at = normalize_date(
            field(el, {"updated", "modified", "updated_at", "lastbuilddate"})
        )
        if title and valid_url(link):
            announcement_at = ""
            if (
                local_name(el.tag) == "item"
                and is_arxiv_preprint(link)
                and urlparse(feed_url).hostname == "rss.arxiv.org"
            ):
                announcement_at = published_at
                published_at = ""
            records.append(
                {
                    "title": title,
                    "url": canonical_url(link),
                    "description": desc,
                    "published_at": published_at,
                    "updated_at": updated_at,
                    "announcement_at": announcement_at,
                    "source": source,
                }
            )
    return records[:30]


def read_feed_body(response):
    """Read bounded plain XML or gzip XML, including servers that omit the header."""
    data = response.read(MAX_FEED_BYTES + 1)
    if len(data) > MAX_FEED_BYTES:
        raise ValueError("Feed response exceeds the compressed size limit")
    headers = getattr(response, "headers", None)
    content_encoding = str(headers.get("Content-Encoding", "") if headers else "")
    encodings = {value.strip().casefold() for value in content_encoding.split(",") if value.strip()}
    gzip_body = data.startswith(b"\x1f\x8b")
    if encodings - {"identity", "gzip", "x-gzip"}:
        raise ValueError("Unsupported feed content encoding")
    if gzip_body or encodings & {"gzip", "x-gzip"}:
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                data = stream.read(MAX_FEED_BYTES + 1)
        except (EOFError, OSError) as error:
            raise ValueError("Invalid gzip feed response") from error
        if len(data) > MAX_FEED_BYTES:
            raise ValueError("Decompressed feed exceeds the size limit")
    return data


def sources():
    custom = os.getenv("RSS_FEEDS", "").strip()
    if not custom:
        return DEFAULT_FEEDS
    # Format: Label|https://feed,Another|https://feed
    feeds = {}
    for spec in custom.split(","):
        if "|" in spec:
            name, url = spec.split("|", 1)
            if urlparse(url.strip()).scheme == "https":
                feeds[name.strip()[:60]] = url.strip()
    return feeds


def public_endpoint(url):
    if not valid_url(url) or urlparse(url).scheme != "https":
        raise ValueError("Source endpoints require public HTTPS URLs")
    p = urlparse(url)
    addresses = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
        raise ValueError("Private and loopback source destinations are forbidden")
    return url


class PublicRedirect(HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_endpoint(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class SameHostRedirect(PublicRedirect):
    def __init__(self, host):
        super().__init__()
        self.host = host.casefold()

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if (urlparse(newurl).hostname or "").casefold() != self.host:
            raise ValueError("Cross-publisher article redirects are not followed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _robots_allowed(url, opener, timeout, cache):
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    if host in cache:
        policy = cache[host]
        return (
            policy.can_fetch(ARTICLE_USER_AGENT, url)
            if isinstance(policy, RobotFileParser)
            else policy
        )
    robots_url = urlunparse(("https", parsed.netloc, "/robots.txt", "", "", ""))
    try:
        public_endpoint(robots_url)
        request = Request(
            robots_url,
            headers={"User-Agent": ARTICLE_USER_AGENT, "Accept-Encoding": "identity"},
        )
        with opener.open(request, timeout=min(3, max(1, timeout))) as response:
            data = response.read(MAX_ROBOTS_BYTES + 1)
        if len(data) > MAX_ROBOTS_BYTES:
            cache[host] = False
            return False
        parser = RobotFileParser()
        parser.parse(data.decode("utf-8-sig", errors="replace").splitlines())
        cache[host] = parser
        return parser.can_fetch(ARTICLE_USER_AGENT, url)
    except HTTPError as error:
        # A missing robots file permits retrieval; authorization errors and server failures do not.
        cache[host] = error.code in (404, 410)
    except (OSError, ValueError, TimeoutError):
        cache[host] = False
    return cache[host]


def fetch_article_page(url, opener, timeout=5):
    """Fetch one public, robots-allowed, bounded HTML page without cookies or cross-host redirects."""
    public_endpoint(url)
    host = (urlparse(url).hostname or "").casefold()
    request = Request(
        url,
        headers={
            "User-Agent": ARTICLE_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8",
            "Accept-Encoding": "identity",
        },
    )
    with opener.open(request, timeout=min(5, max(1, timeout))) as response:
        final_url = response.geturl() if hasattr(response, "geturl") else url
        public_endpoint(final_url)
        if (urlparse(final_url).hostname or "").casefold() != host:
            raise ValueError("Cross-publisher article redirects are not followed")
        headers = getattr(response, "headers", None)
        content_type = ""
        if headers:
            if hasattr(headers, "get_content_type"):
                content_type = headers.get_content_type().casefold()
            else:
                content_type = (
                    str(headers.get("Content-Type", "")).split(";", 1)[0].strip().casefold()
                )
        if content_type and content_type not in (
            "text/html",
            "application/xhtml+xml",
            "text/plain",
        ):
            return {
                "status": "unsupported_content_type",
                "excerpt": "",
                "published_at": "",
                "updated_at": "",
            }
        data = response.read(MAX_ARTICLE_BYTES + 1)
        if len(data) > MAX_ARTICLE_BYTES:
            return {"status": "page_too_large", "excerpt": "", "published_at": "", "updated_at": ""}
        charset = (
            headers.get_content_charset()
            if headers and hasattr(headers, "get_content_charset")
            else None
        )
    try:
        text = data.decode(charset or "utf-8", errors="replace")
    except LookupError:
        text = data.decode("utf-8", errors="replace")
    if content_type == "text/plain":
        excerpt = clean(text, MAX_ARTICLE_CHARS)
        parser = ArticleText()
    else:
        parser = ArticleText()
        parser.feed(text)
        excerpt = parser.excerpt()
    if ARTICLE_INJECTION_RE.search(excerpt):
        return {
            "status": "prompt_injection_rejected",
            "excerpt": "",
            "published_at": "",
            "updated_at": "",
        }
    excerpt = re.sub(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        "[email redacted]",
        excerpt,
        flags=re.IGNORECASE,
    )
    excerpt = re.sub(
        r"(?i)(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,})",
        "[credential redacted]",
        excerpt,
    )
    if not excerpt:
        return {"status": "no_article_text", "excerpt": "", "published_at": "", "updated_at": ""}
    return {
        "status": "fetched",
        "excerpt": excerpt,
        "published_at": normalize_date(parser.published_at),
        "updated_at": normalize_date(parser.updated_at),
        "submitted_at": parser.submitted_at if is_arxiv_preprint(url) else "",
    }


def enrich_articles(stories, max_articles=6, deadline_seconds=18, max_per_host=1):
    """Retrieve first-party pages under a shared deadline and per-host request cap."""
    deadline = time.monotonic() + min(24, max(1, int(deadline_seconds)))
    max_articles = min(6, max(0, int(max_articles)))
    max_per_host = min(3, max(1, int(max_per_host)))
    robots_cache = {}
    host_attempts = {}
    last_request = {}
    enriched = []
    attempts = 0
    for story in stories:
        result = {
            **story,
            "article_excerpt": "",
            "article_published_at": "",
            "article_updated_at": "",
            "submitted_at": "",
            "article_retrieved_at": "",
            "source_url_status": "RSS excerpt only; publisher is not in the first-party fetch allowlist",
        }
        host = (urlparse(story.get("url", "")).hostname or "").casefold()
        if not story.get("primary_source") or not host:
            enriched.append(result)
            continue
        if attempts >= max_articles or host_attempts.get(host, 0) >= max_per_host:
            result["source_url_status"] = "RSS excerpt only; article request budget reached"
            enriched.append(result)
            continue
        if time.monotonic() >= deadline:
            result["source_url_status"] = (
                "RSS excerpt only; article retrieval time budget exhausted"
            )
            enriched.append(result)
            continue
        opener = build_opener(SameHostRedirect(host))
        remaining = max(1, int(deadline - time.monotonic()))
        if not _robots_allowed(story["url"], opener, remaining, robots_cache):
            result["source_url_status"] = (
                "RSS excerpt only; publisher robots policy denied or could not be verified"
            )
            enriched.append(result)
            continue
        delay = 3
        policy = robots_cache[host]
        if isinstance(policy, RobotFileParser):
            delay = max(delay, policy.crawl_delay(ARTICLE_USER_AGENT) or 0)
            rate = policy.request_rate(ARTICLE_USER_AGENT)
            if rate and rate.requests > 0:
                delay = max(delay, rate.seconds / rate.requests)
        wait = max(0, last_request.get(host, 0) + delay - time.monotonic())
        if deadline - time.monotonic() < wait + 1:
            result["source_url_status"] = (
                "RSS excerpt only; article retrieval time budget exhausted"
            )
            enriched.append(result)
            continue
        if wait:
            time.sleep(wait)
        attempts += 1
        host_attempts[host] = host_attempts.get(host, 0) + 1
        last_request[host] = time.monotonic()
        try:
            page = fetch_article_page(
                story["url"], opener, timeout=min(5, max(1, int(deadline - time.monotonic())))
            )
            result["source_url_status"] = page["status"]
            if page["status"] == "fetched":
                result["article_excerpt"] = page["excerpt"]
                result["article_published_at"] = page["published_at"]
                result["article_updated_at"] = page["updated_at"]
                result["submitted_at"] = page.get("submitted_at", "")
                result["article_retrieved_at"] = datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                )
                if not is_arxiv_preprint(story["url"]) and page["published_at"] not in (
                    "",
                    "invalid",
                ):
                    result["published_at"] = page["published_at"]
                if page["updated_at"] not in ("", "invalid"):
                    result["updated_at"] = page["updated_at"]
        except Exception as error:
            result["source_url_status"] = (
                "RSS excerpt only; article request failed (" + type(error).__name__ + ")"
            )
        enriched.append(result)
    return enriched


def relevant_recent(story, max_age_days=None):
    stamps = []
    dates = [story.get(name, "") for name in ("published_at", "updated_at", "announcement_at")]
    for date in dates:
        if not date or date == "invalid":
            continue
        try:
            stamp = datetime.fromisoformat(date.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            stamps.append(stamp.astimezone(timezone.utc))
        except ValueError:
            continue
    if any(dates) and not stamps:
        return False
    if stamps:
        current = datetime.now(timezone.utc)
        latest = max(stamps)
        age_days = max_age_days or int(os.getenv("RSS_MAX_AGE_DAYS", "14"))
        if latest < current - timedelta(days=age_days) or latest > current + timedelta(days=1):
            return False
    keywords = os.getenv(
        "RSS_KEYWORDS",
        "ai,artificial intelligence,machine learning,llm,model,agent,neural,robot,transformer,"
        "generative,coding,developer,mcp,context protocol,open source,inference,hackathon,"
        "indiaai,credits,api,security,vulnerability,automation,vllm,ollama,tensorrt,gemini,"
        "deepmind,gemma,anthropic,claude,openai,chatgpt,codex,copilot",
    ).split(",")
    haystack = (story["title"] + " " + story["description"]).lower()
    return any(
        re.search(r"\b" + re.escape(word.strip().lower()) + r"\b", haystack)
        for word in keywords
        if word.strip()
    )


def fetch_all(
    feed_sources=None, max_sources=10, deadline_seconds=90, max_age_days=None, balanced=False
):
    results = []
    errors = []
    limit = min(200, max(1, int(os.getenv("RSS_LIMIT", "80"))))
    retries = min(2, max(0, int(os.getenv("RSS_RETRIES", "1"))))
    deadline = time.monotonic() + min(180, max(10, int(deadline_seconds)))
    opener = build_opener(PublicRedirect())
    seen = set()
    batches = []
    configured = sources() if feed_sources is None else dict(feed_sources)
    source_limit = min(30, max(1, int(max_sources)))
    for name, url in list(configured.items())[:source_limit]:
        for attempt in range(retries + 1):
            try:
                if time.monotonic() > deadline:
                    raise TimeoutError("Collection time budget exhausted")
                public_endpoint(url)
                req = Request(
                    url,
                    headers={"User-Agent": "SignalDaily/1.0 (+RSS reader; editorial summaries)"},
                )
                with opener.open(req, timeout=min(12, max(1, deadline - time.monotonic()))) as resp:
                    data = read_feed_body(resp)
                batch = [
                    story
                    for story in parse_feed(data, name, url)
                    if relevant_recent(story, max_age_days=max_age_days)
                ]
                if balanced:
                    batches.append(batch)
                    break
                for story in batch:
                    if story["url"] not in seen and len(results) < limit:
                        results.append(story)
                        seen.add(story["url"])
                break
            except Exception as err:
                if attempt < retries and isinstance(err, (OSError, TimeoutError)):
                    time.sleep(0.2 * (attempt + 1))
                    continue
                errors.append(f"{name}: {type(err).__name__} (check feed URL/network)")
                break
        if len(results) >= limit:
            break
    if balanced:
        for row in zip_longest(*batches):
            for story in row:
                if story and story["url"] not in seen:
                    results.append(story)
                    seen.add(story["url"])
                    if len(results) >= limit:
                        return results, errors
    return results, errors


def rank_topic(stories, topic):
    """Rank only supplied feed evidence; this is not unrestricted web search."""
    if not isinstance(topic, str) or len(topic) > 200:
        raise ValueError("Topic must be text of at most 200 characters")
    ignored = {"the", "in", "of", "and", "for", "to", "latest", "developments", "ai"}
    terms = {
        word.rstrip("s")
        for word in re.findall(r"[a-z0-9]+", topic.lower())
        if len(word) > 2 and word not in ignored
    }
    if not topic.strip():
        return list(stories)
    if not terms:
        raise ValueError("Use a specific topic, such as open-source models")
    ranked = []
    for index, story in enumerate(stories):
        title = {word.rstrip("s") for word in re.findall(r"[a-z0-9]+", story["title"].lower())}
        body = {
            word.rstrip("s")
            for word in re.findall(r"[a-z0-9]+", story.get("description", "").lower())
        }
        score = len(terms & title) * 3 + len(terms & body)
        if score:
            ranked.append((score, index, story))
    return [story for _, _, story in sorted(ranked, key=lambda row: (-row[0], row[1]))]
