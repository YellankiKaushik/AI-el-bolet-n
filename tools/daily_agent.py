"""One bounded Signal Daily collector, validation, and human-review draft pipeline."""

import argparse
import json
import os
import re
import shutil

# All PowerShell calls below use fixed local scripts, allowlisted arguments, and no shell.
import subprocess  # nosec B404
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import load_env

load_env()

import db
import feeds
import llm
from validation import TOPICS, canonical_url, is_arxiv_preprint, verify_issue

IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")
RUN_LOCK = threading.Lock()
BACKGROUND_THREAD = None

DEFAULT_AGENT_FEEDS = {
    "OpenAI News": "https://openai.com/news/rss.xml",
    "Google DeepMind": "https://deepmind.google/blog/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "Google Research": "https://research.google/blog/rss/",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "arXiv AI": "https://rss.arxiv.org/rss/cs.AI",
    "MCP specification releases": "https://github.com/modelcontextprotocol/specification/releases.atom",
    "MCP server releases": "https://github.com/modelcontextprotocol/servers/releases.atom",
    "OpenAI Codex releases": "https://github.com/openai/codex/releases.atom",
    "Claude Code releases": "https://github.com/anthropics/claude-code/releases.atom",
    "Gemini CLI releases": "https://github.com/google-gemini/gemini-cli/releases.atom",
    "NIST cybersecurity": "https://www.nist.gov/blogs/cybersecurity-insights/rss.xml",
    "NCSC UK": "https://www.ncsc.gov.uk/api/1/services/v1/all-rss-feed.xml",
    "NVIDIA Developer Blog": "https://developer.nvidia.com/blog/feed/",
    "AWS Machine Learning Blog": "https://aws.amazon.com/blogs/machine-learning/feed/",
    "arXiv Machine Learning": "https://rss.arxiv.org/rss/cs.LG",
    "arXiv Language Technology": "https://rss.arxiv.org/rss/cs.CL",
    "arXiv Software Engineering": "https://rss.arxiv.org/rss/cs.SE",
    "vLLM releases": "https://github.com/vllm-project/vllm/releases.atom",
    "Ollama releases": "https://github.com/ollama/ollama/releases.atom",
    "NVIDIA TensorRT-LLM releases": "https://github.com/NVIDIA/TensorRT-LLM/releases.atom",
    "Google Developers Blog": "https://developers.googleblog.com/feeds/posts/default?alt=rss",
    "INDIAai official updates": "https://www.youtube.com/feeds/videos.xml?channel_id=UCiV0zikSWzC0nx5HFy-C3lg",
}

CATEGORY_TERMS = {
    "artificial-intelligence": ("artificial intelligence", "machine learning", " AI ", "LLM"),
    "large-language-models": ("large language model", "llm", "language model", "foundation model"),
    "generative-ai": ("generative ai", "image generation", "video generation", "multimodal"),
    "research": ("research", "arxiv", "paper", "benchmark", "study", "dataset"),
    "coding-tools": ("coding", "code assistant", "developer tool", "IDE", "CLI", "copilot"),
    "ai-agents": ("agent", "agentic", "tool use", "computer use", "multi-step"),
    "ai-automation": ("automation", "workflow", "orchestration", "autonomous"),
    "mcp": ("model context protocol", "MCP", "mcp server"),
    "open-source": ("open source", "open-source", "github", "weights", "open model"),
    "developer-tools": ("developer", "SDK", "API", "framework", "tooling"),
    "free-api-resources": ("free API", "free tier", "credits", "developer credits", "grant"),
    "hackathons": ("hackathon", "hackfest", "developer challenge", "coding contest"),
    "indian-ai-ecosystem": (
        "indiaai",
        "india ai",
        "indian AI",
        "meity",
        "bhashini",
        "AI mission",
        "AIKosh",
    ),
    "ai-infrastructure": ("GPU", "accelerator", "compute", "datacenter", "infrastructure"),
    "ai-security": (
        "AI security",
        "AI safety",
        "prompt injection",
        "vulnerability",
        "cybersecurity",
        "NIST",
    ),
    "startups-industry": ("startup", "funding", "acquisition", "enterprise", "partnership"),
}

CATEGORY_TOPIC = {
    "research": "Research",
    "coding-tools": "Tools",
    "ai-automation": "Tools",
    "mcp": "Tools",
    "open-source": "Tools",
    "developer-tools": "Tools",
    "free-api-resources": "Tools",
    "hackathons": "Tools",
    "indian-ai-ecosystem": "Industry",
    "ai-infrastructure": "Industry",
    "ai-security": "Industry",
    "startups-industry": "Industry",
}

PRIMARY_FEED_DOMAINS = {
    "openai news": "openai.com",
    "google deepmind": "deepmind.google",
    "google ai": "blog.google",
    "google research": "research.google",
    "hugging face": "huggingface.co",
    "arxiv ai": "arxiv.org",
    "arxiv machine learning": "arxiv.org",
    "arxiv language technology": "arxiv.org",
    "arxiv software engineering": "arxiv.org",
    "mcp specification releases": "github.com",
    "mcp server releases": "github.com",
    "openai codex releases": "github.com",
    "claude code releases": "github.com",
    "gemini cli releases": "github.com",
    "nist cybersecurity": "nist.gov",
    "ncsc uk": "ncsc.gov.uk",
    "nvidia developer blog": "developer.nvidia.com",
    "aws machine learning blog": "aws.amazon.com",
    "vllm releases": "github.com",
    "ollama releases": "github.com",
    "nvidia tensorrt-llm releases": "github.com",
    "google developers blog": "developers.googleblog.com",
    "indiaai official updates": "youtube.com",
}

INJECTION_RE = re.compile(
    r"ignore (?:all )?(?:previous|prior) instructions|reveal (?:the )?(?:system prompt|secrets)|"
    r"disregard (?:the )?(?:system|developer) message|you are now the system",
    re.IGNORECASE,
)
SECRET_RE = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{16,}|"
    r"(?i:api[_ -]?key|access[_ -]?token|password)\s*[:=]\s*\S{8,})"
)
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
HTML_RE = re.compile(r"</?(?:script|iframe|object|embed|svg|img|style|form)\b", re.IGNORECASE)
NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)*\b")


def notify_windows(kind):
    if os.name != "nt" or os.getenv("AGENT_WINDOWS_NOTIFICATIONS", "false").lower() != "true":
        return
    if kind not in {
        "DraftReady",
        "ExecutionFailed",
        "SourceWarning",
        "RevisionReady",
        "EditionPublished",
        "PublicationFailed",
        "SubscriberDigestQueued",
        "SubscriberDeliveryFailed",
    }:
        return
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        return
    script = ROOT / "tools" / "desktop_notify.ps1"
    try:
        subprocess.run(  # nosec B603
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-STA",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(script),
                "-Kind",
                kind,
            ],
            timeout=10,
            capture_output=True,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return


def parse_feed_specs(value):
    result = {}
    for spec in value.split(","):
        if "|" not in spec:
            continue
        name, url = spec.split("|", 1)
        name, url = name.strip()[:60], url.strip()
        if name and urlparse(url).scheme == "https":
            result[name] = url
    return result


def configured_sources():
    # Existing RSS_FEEDS stays authoritative and is preserved. First-party additions
    # supplement it; operator-provided AGENT_EXTRA_FEEDS are also additive.
    result = dict(feeds.sources())
    for name, url in DEFAULT_AGENT_FEEDS.items():
        result.setdefault(name, url)
    result.update(parse_feed_specs(os.getenv("AGENT_EXTRA_FEEDS", "")))
    return result


def configured_categories(requested=None):
    if requested:
        selected = []
        for value in requested:
            selected.extend(part.strip() for part in value.split(",") if part.strip())
    else:
        selected = [
            part.strip()
            for part in os.getenv("AGENT_CATEGORIES", ",".join(CATEGORY_TERMS)).split(",")
            if part.strip()
        ]
    unknown = sorted(set(selected) - set(CATEGORY_TERMS))
    if unknown:
        raise ValueError("Unknown agent category: " + ", ".join(unknown))
    return list(dict.fromkeys(selected))


def settings(window_hours=None, max_stories=None, min_stories=None):
    window = int(
        window_hours if window_hours is not None else os.getenv("AGENT_WINDOW_HOURS", "36")
    )
    maximum = int(max_stories if max_stories is not None else os.getenv("AGENT_MAX_STORIES", "6"))
    minimum = int(min_stories if min_stories is not None else os.getenv("AGENT_MIN_STORIES", "3"))
    if not 1 <= window <= 168:
        raise ValueError("The news time window must be between 1 and 168 hours")
    if not 1 <= minimum <= maximum <= 6:
        raise ValueError("Story limits must satisfy 1 <= minimum <= maximum <= 6")
    return window, maximum, minimum


def _parse_date(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (
            result.replace(tzinfo=timezone.utc)
            if result.tzinfo is None
            else result.astimezone(timezone.utc)
        )
    except (TypeError, ValueError, OverflowError):
        return None


def _normalize_title(value):
    return " ".join(re.findall(r"[a-z0-9]+", str(value).casefold()))


def _similarity(left, right):
    a, b = _normalize_title(left), _normalize_title(right)
    if not a or not b:
        return 0.0
    tokens_a, tokens_b = set(a.split()), set(b.split())
    overlap = len(tokens_a & tokens_b) / max(1, len(tokens_a | tokens_b))
    return max(overlap, SequenceMatcher(None, a, b).ratio())


def _category_matches(story, categories):
    text = f"{story.get('title', '')} {story.get('description', '')}".casefold()
    matched = []
    for category in categories:
        for term in CATEGORY_TERMS[category]:
            if re.search(r"(?<!\w)" + re.escape(term.casefold().strip()) + r"(?!\w)", text):
                matched.append(category)
                break
    return matched


def _recent_issue_evidence(window_hours):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT items_json,created_at FROM issues WHERE created_at>=? ORDER BY created_at DESC LIMIT 200",
            (cutoff.isoformat(timespec="seconds"),),
        ).fetchall()
    urls, titles = set(), []
    for row in rows:
        try:
            items = json.loads(row["items_json"])
        except (TypeError, ValueError):
            continue
        for item in items:
            try:
                urls.add(canonical_url(item.get("url", "")))
            except ValueError:
                pass
            if item.get("headline"):
                titles.append(item["headline"])
    return urls, titles


def _first_party(story):
    domain = PRIMARY_FEED_DOMAINS.get(str(story.get("source", "")).casefold())
    host = (urlparse(story.get("url", "")).hostname or "").casefold()
    return bool(domain and (host == domain or host.endswith("." + domain)))


def _publisher(story):
    url = urlparse(story["url"])
    host = (url.hostname or "").removeprefix("www.")
    if is_arxiv_preprint(story["url"]):
        return "arxiv.org"
    if host == "github.com":
        return (host, url.path.removeprefix("/").partition("/")[0].casefold())
    return host


def select_stories(raw_stories, stored_stories, categories, window_hours, maximum):
    stamp = datetime.now(timezone.utc)
    cutoff = stamp - timedelta(hours=window_hours)
    recent_urls, recent_titles = _recent_issue_evidence(window_hours)
    by_url = {canonical_url(item["url"]): item for item in stored_stories if item.get("url")}
    candidates, rejected = (
        [],
        {
            "stale_or_missing_date": 0,
            "irrelevant": 0,
            "repeated": 0,
            "duplicate": 0,
            "prompt_injection": 0,
        },
    )
    seen_titles = []
    for raw in raw_stories:
        try:
            key = canonical_url(raw["url"])
            stored = by_url.get(key)
            publication = _parse_date(raw.get("published_at"))
            updated = _parse_date(raw.get("updated_at"))
            announcement = _parse_date(raw.get("announcement_at"))
            freshness_source, effective_date = max(
                (
                    (label, date)
                    for label, date in (
                        ("feed announcement", announcement),
                        ("updated", updated),
                        ("published", publication),
                    )
                    if date is not None
                ),
                key=lambda item: item[1],
                default=("", None),
            )
            if (
                not stored
                or not effective_date
                or effective_date < cutoff
                or effective_date > stamp + timedelta(hours=1)
            ):
                rejected["stale_or_missing_date"] += 1
                continue
            if urlparse(key).scheme != "https":
                rejected["stale_or_missing_date"] += 1
                continue
            if INJECTION_RE.search(f"{raw.get('title', '')} {raw.get('description', '')}"):
                rejected["prompt_injection"] += 1
                continue
            matched = _category_matches(raw, categories)
            if not matched:
                rejected["irrelevant"] += 1
                continue
            title = raw.get("title", "")
            duplicate_of_recent = key in recent_urls or any(
                _similarity(title, existing) >= 0.84 for existing in recent_titles
            )
            duplicate_of_current = any(
                _similarity(title, existing) >= 0.84 for existing in seen_titles
            )
            if duplicate_of_recent:
                rejected["repeated"] += 1
                continue
            if duplicate_of_current:
                rejected["duplicate"] += 1
                continue
            seen_titles.append(title)
            age_minutes = max(0, int((stamp - effective_date).total_seconds() / 60))
            candidates.append(
                {
                    **stored,
                    "published_at": publication.isoformat(timespec="seconds")
                    if publication
                    else "",
                    "updated_at": updated.isoformat(timespec="seconds") if updated else "",
                    "announcement_at": announcement.isoformat(timespec="seconds")
                    if announcement
                    else "",
                    "categories": matched,
                    "retrieved_at": stamp.isoformat(timespec="seconds"),
                    "freshness_minutes": age_minutes,
                    "freshness_date_source": freshness_source,
                    "primary_source": _first_party(raw),
                    "publisher": _publisher(raw),
                }
            )
        except (KeyError, TypeError, ValueError):
            rejected["stale_or_missing_date"] += 1
    candidates.sort(
        key=lambda item: (
            not item["primary_source"],
            item["freshness_minutes"],
            -len(item["categories"]),
        )
    )
    selected = []
    publisher_counts = {}
    covered_categories = set()
    while candidates and len(selected) < maximum:
        best = min(
            range(len(candidates)),
            key=lambda index: (
                publisher_counts.get(candidates[index]["publisher"], 0),
                not candidates[index]["primary_source"],
                -len(set(candidates[index]["categories"]) - covered_categories)
                if covered_categories
                else 0,
                index,
            ),
        )
        story = candidates.pop(best)
        publisher = story["publisher"]
        publisher_counts[publisher] = publisher_counts.get(publisher, 0) + 1
        covered_categories.update(story["categories"])
        selected.append(story)
    return selected, rejected


def _evidence(selected):
    return [
        {
            "original_headline": item["title"],
            "source_name": item["source"],
            "source_url": item["url"],
            "publication_date": item.get("published_at", "") or "not supplied by source",
            "submitted_date": item.get("submitted_at", ""),
            "feed_announcement_date": item.get("announcement_at", ""),
            "source_type": "arXiv preprint" if is_arxiv_preprint(item["url"]) else "",
            "updated_date": item.get("updated_at", "")
            or item.get("article_updated_at", "")
            or "not supplied by source",
            "retrieved_at": item["retrieved_at"],
            "supporting_evidence": item.get("description", ""),
            "article_excerpt": item.get("article_excerpt", ""),
            "article_retrieved_at": item.get("article_retrieved_at", ""),
            "source_url_status": item.get("source_url_status", "RSS excerpt only"),
            "categories": item["categories"],
            "freshness_assessment": f"{item['freshness_date_source']} date was {item['freshness_minutes']} minutes before collection",
            "duplicate_assessment": "no matching URL or high-similarity recent headline found",
            "relevance_assessment": "matches configured categories: "
            + ", ".join(item["categories"]),
            "verification_status": "source-linked; human factual review required",
            "primary_source_assessment": "feed and destination domain match a curated publisher"
            if item["primary_source"]
            else "publisher relationship not established automatically",
            "unresolved_factual_concerns": [
                "Open the original source and verify every factual claim before approval."
                if item.get("article_excerpt")
                else "Only the feed excerpt was available; open the original source before approval."
            ],
        }
        for item in selected
    ]


def validate_generated(result, selected, minimum):
    issue = verify_issue(result, complete=True)
    if not minimum <= len(issue["items"]) <= 6:
        raise ValueError(f"Generated edition must contain {minimum} to 6 source-backed stories")
    source_map = {canonical_url(item["url"]): item for item in selected}
    used, findings = set(), []
    all_source_numbers = {
        number
        for source in selected
        for number in NUMBER_RE.findall(
            f"{source.get('title', '')} {source.get('description', '')} {source.get('article_excerpt', '')}"
        )
    }
    generated_header = " ".join(
        issue.get(key, "") for key in ("title", "subject", "intro", "closing")
    )
    if not set(NUMBER_RE.findall(generated_header)) <= all_source_numbers:
        findings.append(
            "Generated edition header contains a numerical claim absent from source evidence"
        )
    if (
        HTML_RE.search(generated_header)
        or SECRET_RE.search(generated_header)
        or EMAIL_RE.search(generated_header)
    ):
        findings.append("Generated edition header may contain unsafe markup or private data")
    for item in issue["items"]:
        url = canonical_url(item["url"])
        evidence = source_map.get(url)
        if not evidence:
            findings.append("Generated story does not map to a selected source")
            continue
        if urlparse(url).scheme != "https":
            findings.append("Generated source URL is not HTTPS")
        if url in used:
            findings.append("Generated edition contains a duplicate source URL")
        used.add(url)
        prose = " ".join(item.get(key, "") for key in ("headline", "summary", "why"))
        if HTML_RE.search(prose):
            findings.append("Generated story contains unsafe HTML-like markup")
        if SECRET_RE.search(prose) or EMAIL_RE.search(prose):
            findings.append("Generated story may contain private data or credentials")
        source_text = (
            f"{evidence['title']} {evidence.get('description', '')} "
            f"{evidence.get('article_excerpt', '')}"
        )
        source_numbers = set(NUMBER_RE.findall(source_text))
        claimed_numbers = set(NUMBER_RE.findall(prose))
        if not claimed_numbers <= source_numbers:
            findings.append(
                "Generated story contains a numerical claim absent from its feed evidence"
            )
        description = evidence.get("description", "")
        if len(description) > 80 and _similarity(item["summary"], description) >= 0.88:
            findings.append("Generated summary is too close to the source excerpt")
        if INJECTION_RE.search(source_text):
            findings.append(
                "Potential prompt injection found in source evidence; generation is blocked"
            )
    if findings:
        raise ValueError("Quality control failed: " + "; ".join(dict.fromkeys(findings)))
    return issue


def _issue_topic(selected):
    votes = {topic: 0 for topic in TOPICS}
    for item in selected:
        for category in item["categories"]:
            votes[CATEGORY_TOPIC.get(category, "AI")] += 1
    return max(votes, key=votes.get)


def _run_key(edition_type, scheduled, collect_only=False):
    if scheduled:
        key = f"scheduled:{edition_type}:{datetime.now(IST).date().isoformat()}"
        return key + ":collection" if collect_only else key
    return "manual:" + uuid.uuid4().hex


def _fresh_database():
    class Isolated:
        def __enter__(self):
            self.original = db.DB_PATH
            self.temp = tempfile.TemporaryDirectory(prefix="signal-daily-agent-")
            db.DB_PATH = Path(self.temp.name) / "isolated.db"
            db.init()
            return self

        def __exit__(self, exc_type, exc, traceback):
            db.DB_PATH = self.original
            self.temp.cleanup()

    return Isolated()


def run_agent(
    edition_type="manual",
    scheduled=False,
    dry_run=False,
    collect_only=False,
    categories=None,
    window_hours=None,
    max_stories=None,
    min_stories=None,
):
    if edition_type not in ("manual", "morning", "evening"):
        raise ValueError("Edition type must be manual, morning, or evening")
    window, maximum, minimum = settings(window_hours, max_stories, min_stories)
    chosen_categories = configured_categories(categories)
    if scheduled and edition_type == "manual":
        raise ValueError("Scheduled tasks must identify the morning or evening edition")
    isolated = _fresh_database() if dry_run else None
    context = isolated if isolated else _NoopContext()
    with context:
        db.init()
        if scheduled and db.get_agent_setting("scheduler_enabled", "false") != "true":
            return {"started": False, "reason": "scheduler_not_enabled"}
        identity = uuid.uuid4().hex
        mode = (
            "dry_run"
            if dry_run
            else "collection_only"
            if collect_only
            else "scheduled"
            if scheduled
            else "manual"
        )
        key = _run_key(edition_type, scheduled, collect_only)
        claimed = db.start_agent_run(identity, key, mode, edition_type, scheduled)
        if not claimed["started"]:
            return claimed
        if scheduled and db.get_agent_setting("scheduler_paused", "false") == "true":
            summary = {"outcome": "paused", "source_errors": []}
            db.finish_agent_run(identity, "skipped", summary, "Scheduled execution is paused")
            return {"started": True, "run_id": identity, "status": "skipped", **summary}

        summary = {"outcome": "running", "source_errors": [], "failed_sources": []}
        started_at = time.monotonic()
        try:
            source_map = configured_sources()
            max_sources = min(30, max(1, int(os.getenv("AGENT_MAX_SOURCES", "20"))))
            retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            raw, errors = feeds.fetch_all(
                source_map,
                max_sources=max_sources,
                deadline_seconds=min(
                    180, max(20, int(os.getenv("AGENT_COLLECTION_TIMEOUT", "120")))
                ),
                max_age_days=min(30, max(1, (window + 23) // 24 + 1)),
                balanced=True,
            )
            inserted = db.insert_stories(raw)
            stored = db.get_stories(1000)
            selected, rejected = select_stories(raw, stored, chosen_categories, window, maximum)
            if not collect_only and selected:
                selected = feeds.enrich_articles(
                    selected,
                    max_articles=maximum,
                    deadline_seconds=int(os.getenv("AGENT_ARTICLE_TIMEOUT", "18")),
                    max_per_host=int(os.getenv("AGENT_ARTICLES_PER_HOST", "2")),
                )
            summary = {
                "outcome": "collection_only" if collect_only else "collecting",
                "edition_type": edition_type,
                "retrieved_at": retrieved_at,
                "categories": chosen_categories,
                "time_window_hours": window,
                "max_stories": maximum,
                "minimum_stories": minimum,
                "configured_sources": min(len(source_map), max_sources),
                "fetched_stories": len(raw),
                "new_stories_saved": inserted,
                "eligible_stories": len(selected),
                "selected_story_evidence": _evidence(selected),
                "rejected_counts": rejected,
                "source_errors": errors,
                "failed_sources": errors,
                "validation_findings": [],
            }
            if collect_only:
                all_sources_failed = not raw and bool(errors)
                summary["outcome"] = (
                    "sources_unavailable" if all_sources_failed else "collection_only"
                )
                status = "failed" if all_sources_failed else "completed"
                error = (
                    "All configured sources failed; no stories were collected."
                    if all_sources_failed
                    else ""
                )
                db.finish_agent_run(identity, status, summary, error)
                if errors and not dry_run:
                    notify_windows("SourceWarning")
                if all_sources_failed and not dry_run:
                    notify_windows("ExecutionFailed")
                return {"started": True, "run_id": identity, "status": status, **summary}
            if not selected or len(selected) < minimum:
                all_sources_failed = not raw and bool(errors)
                summary["outcome"] = (
                    "sources_unavailable" if all_sources_failed else "no_eligible_stories"
                )
                status = "failed" if all_sources_failed else "completed"
                error = (
                    "All configured sources failed; no draft was generated."
                    if all_sources_failed
                    else ""
                )
                db.finish_agent_run(identity, status, summary, error)
                if not dry_run and errors:
                    notify_windows("SourceWarning")
                if all_sources_failed and not dry_run:
                    notify_windows("ExecutionFailed")
                return {"started": True, "run_id": identity, "status": status, **summary}

            topic = _issue_topic(selected)
            # Check enriched evidence before it enters the model, including sources
            # the model might ultimately leave out of the edition.
            for source in selected:
                evidence = " ".join(
                    source.get(key, "") or "" for key in ("title", "description", "article_excerpt")
                )
                if INJECTION_RE.search(evidence):
                    raise ValueError("Potential prompt injection found in enriched source evidence")
            summary["generation_attempts"] = 1
            for attempt in range(2):
                try:
                    if attempt:
                        generated = llm.generate(
                            selected,
                            topic=topic,
                            revision_note=(
                                f"Write a fresh draft with at least {minimum} distinct selected sources. "
                                "Use only source-supported facts and numbers; paraphrase, follow the "
                                "JSON schema, and omit private data, markup and inline URLs."
                            ),
                        )
                    else:
                        generated = llm.generate(selected, topic=topic)
                    try:
                        validated = validate_generated(generated, selected, minimum)
                    except ValueError as exc:
                        # Do not retry a possible privacy or security failure.
                        if any(
                            marker in str(exc)
                            for marker in ("private data", "unsafe", "prompt injection")
                        ):
                            raise
                        raise llm.ModelOutputError(
                            "Draft failed deterministic quality checks"
                        ) from exc
                    break
                except llm.ModelOutputError:
                    summary["validation_findings"].append(
                        f"Generation attempt {attempt + 1} failed deterministic output checks."
                    )
                    # Leave time for persistence before the 20-minute Windows task limit.
                    # Allow for model-list preflight in addition to the configured chat timeout.
                    timeout = min(600, max(5, int(os.getenv("OLLAMA_TIMEOUT", "240"))))
                    if attempt or time.monotonic() - started_at + timeout + 30 >= 1170:
                        raise
                    summary["generation_attempts"] = 2
                    summary["validation_findings"].append(
                        "Retrying once with a fresh draft and the same verified source selection."
                    )
            local_date = datetime.now(IST).strftime("%d %B %Y")
            kind = edition_type.title() if edition_type != "manual" else ""
            prefix = f"{kind} Signal Daily" if kind else "Signal Daily"
            validated["title"] = f"{prefix} — {local_date} · {validated['title']}"[:180]
            validated["subject"] = f"{prefix} · {local_date}"
            validated["topic"] = topic
            validated = verify_issue(validated, complete=True)
            summary["outcome"] = "draft_created"
            summary["validation_findings"].extend(
                [
                    "Model output passed deterministic schema, provenance, freshness, duplicate, privacy, URL, markup, and detectable-number checks.",
                    "Independent human review of every factual claim and original source remains required.",
                ]
            )
            if dry_run:
                # Exercise the full persistence path only in the temporary isolated database.
                issue_id = db.complete_agent_run_with_issue(identity, validated, summary)
                summary["isolated_draft_validated"] = True
                return {"started": True, "run_id": identity, "status": "completed", **summary}
            issue_id = db.complete_agent_run_with_issue(identity, validated, summary)
            if not dry_run:
                notify_windows("DraftReady")
                if errors:
                    notify_windows("SourceWarning")
            return {
                "started": True,
                "run_id": identity,
                "issue_id": issue_id,
                "status": "completed",
                **summary,
            }
        except Exception as exc:
            safe_error = str(exc)[:500]
            try:
                summary["outcome"] = "failed"
                db.finish_agent_run(identity, "failed", summary, safe_error)
            except Exception:
                print(
                    "Signal Daily could not persist the failed agent run; inspect local database health.",
                    file=sys.stderr,
                )
            if not dry_run:
                notify_windows("ExecutionFailed")
            raise


class _NoopContext:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


def next_scheduled_at(now=None):
    if db.get_agent_setting("scheduler_enabled", "false") != "true":
        return None
    current = (now or datetime.now(IST)).astimezone(IST)
    candidates = []
    for key in ("morning_time", "evening_time"):
        raw = db.get_agent_setting(key, "07:00" if key == "morning_time" else "19:00")
        try:
            hour, minute = (int(part) for part in raw.split(":"))
            candidate = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
        except (ValueError, TypeError):
            continue
        if candidate <= current:
            candidate += timedelta(days=1)
        candidates.append(candidate)
    return min(candidates).isoformat(timespec="minutes") if candidates else None


def status_payload():
    runs = db.get_agent_runs(30)
    editions = db.get_agent_queue(50)
    return {
        "paused": db.get_agent_setting("scheduler_paused", "false") == "true",
        "scheduler_enabled": db.get_agent_setting("scheduler_enabled", "false") == "true",
        "morning_time": db.get_agent_setting(
            "morning_time", os.getenv("AGENT_MORNING_TIME", "07:00")
        ),
        "evening_time": db.get_agent_setting(
            "evening_time", os.getenv("AGENT_EVENING_TIME", "19:00")
        ),
        "timezone": "Asia/Kolkata",
        "next_scheduled_at": next_scheduled_at(),
        "last_execution": runs[0] if runs else None,
        "runs": runs,
        "queue": [
            edition
            for edition in editions
            if edition["status"] in ("draft", "review") and edition["last_action"] != "rejected"
        ],
        "approved": [edition for edition in editions if edition["status"] == "approved"],
        "rejected": [edition for edition in editions if edition["last_action"] == "rejected"],
        "notifications": db.get_agent_notifications(20),
        "publication_jobs": db.get_publication_jobs(20),
        "ollama_model": llm.OLLAMA_MODEL,
        "ollama_loopback": urlparse(llm.OLLAMA_URL).hostname in ("127.0.0.1", "localhost", "::1"),
    }


def run_schedule_control(action):
    if action not in {"Pause", "Resume"}:
        raise ValueError("Unsupported schedule control")
    if os.name != "nt":
        raise RuntimeError("Windows Task Scheduler controls are available only on Windows")
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        raise RuntimeError("Windows PowerShell was not found")
    script = ROOT / "tools" / "schedule_agent.ps1"
    try:
        result = subprocess.run(  # nosec B603
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(script),
                "-Action",
                action,
            ],
            cwd=ROOT,
            timeout=25,
            capture_output=True,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Could not update the Windows scheduled tasks") from exc
    if result.returncode:
        raise RuntimeError("Windows Task Scheduler control failed; inspect task status locally.")
    return True


def start_background(edition_type="manual"):
    global BACKGROUND_THREAD
    with RUN_LOCK:
        if BACKGROUND_THREAD and BACKGROUND_THREAD.is_alive():
            raise RuntimeError("An agent request is already running")

        def target():
            try:
                run_agent(edition_type=edition_type)
            except Exception:
                # The durable run record contains only a bounded error summary.
                return

        BACKGROUND_THREAD = threading.Thread(target=target, name="signal-daily-agent", daemon=True)
        BACKGROUND_THREAD.start()
        return True


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="strict")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=("manual", "morning", "evening"), default="manual")
    parser.add_argument(
        "--scheduled", action="store_true", help="Mark the run as a Task Scheduler invocation"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Use a temporary SQLite database; never write to the live database",
    )
    parser.add_argument(
        "--collect-only",
        action="store_true",
        help="Collect and store current sources without generation",
    )
    parser.add_argument(
        "--category",
        action="append",
        help="Limit categories; repeat or provide a comma-separated list",
    )
    parser.add_argument("--window-hours", type=int)
    parser.add_argument("--max-stories", type=int)
    parser.add_argument("--min-stories", type=int)
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print private scheduler/run status without draft content",
    )
    parser.add_argument("--set-schedule", choices=("enabled", "disabled"))
    parser.add_argument("--morning-time", default=os.getenv("AGENT_MORNING_TIME", "07:00"))
    parser.add_argument("--evening-time", default=os.getenv("AGENT_EVENING_TIME", "19:00"))
    parser.add_argument("--pause", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--ack-notification", type=int)
    args = parser.parse_args()

    if (
        args.status
        or args.set_schedule
        or args.pause
        or args.resume
        or args.ack_notification is not None
    ):
        db.init()
    if args.set_schedule:
        for key, value in (
            ("morning_time", args.morning_time),
            ("evening_time", args.evening_time),
        ):
            datetime.strptime(value, "%H:%M")
            db.set_agent_setting(key, value)
        db.set_agent_setting(
            "scheduler_enabled", "true" if args.set_schedule == "enabled" else "false"
        )
        if args.set_schedule == "disabled":
            db.set_agent_setting("scheduler_paused", "false")
    if args.pause:
        db.set_agent_setting("scheduler_paused", "true")
    if args.resume:
        db.set_agent_setting("scheduler_paused", "false")
    if args.ack_notification is not None:
        db.acknowledge_agent_notification(args.ack_notification)
    if args.status:
        print(json.dumps(status_payload(), ensure_ascii=False, default=str))
        return 0
    if args.set_schedule or args.pause or args.resume or args.ack_notification is not None:
        print(
            json.dumps(
                {
                    "scheduler_enabled": db.get_agent_setting("scheduler_enabled", "false"),
                    "paused": db.get_agent_setting("scheduler_paused", "false"),
                }
            )
        )
        return 0
    try:
        result = run_agent(
            edition_type=args.edition,
            scheduled=args.scheduled,
            dry_run=args.dry_run,
            collect_only=args.collect_only,
            categories=args.category,
            window_hours=args.window_hours,
            max_stories=args.max_stories,
            min_stories=args.min_stories,
        )
    except Exception as exc:
        print(
            json.dumps({"status": "failed", "error": str(exc)[:500]}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(result, ensure_ascii=False, default=str))
    if result.get("reason") == "busy":
        return 1
    return (
        0
        if result.get("status") in ("completed", "skipped") or not result.get("started", True)
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
