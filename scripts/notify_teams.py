#!/usr/bin/env python3
"""Best-effort Microsoft Teams notification on a failing compliance gate.

Reads the webhook from $TEAMS_WEBHOOK. Never fails the build — notification is
a side channel, not a gate. Posts a simple MessageCard summarizing the verdict.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--score", required=True)
    ap.add_argument("--environment", required=True)
    args = ap.parse_args()

    webhook = os.environ.get("TEAMS_WEBHOOK", "").strip()
    if not webhook:
        print("No TEAMS_WEBHOOK configured; skipping notification.")
        return 0

    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    run_url = f"{server}/{repo}/actions/runs/{run_id}" if repo and run_id else server

    card = {
        "@type": "MessageCard",
        "@context": "https://schema.org/extensions",
        "themeColor": "cf222e",
        "summary": f"CIS gate failed for {args.environment}",
        "title": f"🛡️ CIS compliance gate FAILED — {args.environment}",
        "sections": [{
            "facts": [
                {"name": "Environment", "value": args.environment},
                {"name": "Overall score", "value": f"{args.score}%"},
                {"name": "Repository", "value": repo or "n/a"},
            ],
            "markdown": True,
        }],
        "potentialAction": [{
            "@type": "OpenUri",
            "name": "View workflow run",
            "targets": [{"os": "default", "uri": run_url}],
        }],
    }

    data = json.dumps(card).encode("utf-8")
    req = urllib.request.Request(
        webhook, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 (trusted webhook)
            print(f"Teams notification sent (HTTP {resp.status}).")
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"::warning::Teams notification failed (ignored): {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
