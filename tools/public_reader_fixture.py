"""Create an isolated, explicitly fictional browser-test build; never commit it."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
from tools import build_public, public_editions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="public-browser-fixture")
    args = parser.parse_args()
    from tools.demo import workspace

    root = workspace(args.name)
    root.mkdir(parents=True, exist_ok=False)
    db.DB_PATH = root / "fictional.db"
    db.init()
    content = root / "public"
    editions = content / "editions"
    editions.mkdir(parents=True)
    (content / "settings.json").write_text(
        json.dumps({"signup_enabled": True, "buttondown_username": "synthetic-test-only"}),
        encoding="utf-8",
    )
    for topic in ("AI", "Research", "Tools"):
        payload = {
            "title": f"Synthetic {topic.lower()} briefing — fictional test only",
            "subject": "Fictional browser test",
            "topic": topic,
            "intro": f"A synthetic {topic.lower()} edition for visual testing. No real news is represented.",
            "closing": "Fictional takeaway used only in an isolated local fixture.",
            "items": [
                {
                    "headline": "Fictional source-backed example",
                    "summary": "This synthetic story demonstrates the reader layout and source attribution.",
                    "why": "Verify readability and accessibility without publishing real content.",
                    "source": "Example source",
                    "url": "https://example.org/fictional-" + topic.lower(),
                    "published_at": "2026-12-20",
                }
            ],
        }
        identity = db.create_issue(payload)
        db.review(identity)
        db.approve(identity)
        db.publish(identity)
        public_editions.export(
            db.DB_PATH,
            identity,
            db.get_issue(issue_id=identity)["version"],
            editions,
            public_editions.CONFIRMATION,
        )
    count = build_public.build(root / "site", build_public.render(content))
    print(
        f"Built {count} synthetic test files in ignored {root / 'site'}; no network or real data used"
    )


if __name__ == "__main__":
    main()
