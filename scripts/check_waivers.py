#!/usr/bin/env python3
"""Fail the build if any waiver is expired.

Run in pre-flight so stale exceptions cannot silently keep suppressing findings.
Expired waivers must be renewed (new expiry + re-approval) or deleted.
"""
from __future__ import annotations

import argparse
import sys

from _common import load_yaml, parse_date, today


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--waivers", required=True)
    args = ap.parse_args()

    data = load_yaml(args.waivers) or {}
    expired: list[str] = []
    upcoming: list[str] = []
    now = today()

    for w in data.get("waivers") or []:
        wid = w.get("id", "<no-id>")
        exp = w.get("expires")
        if not exp:
            continue
        try:
            exp_date = parse_date(exp)
        except ValueError:
            print(f"::error::Waiver '{wid}' has invalid expires '{exp}'")
            expired.append(wid)
            continue
        days = (exp_date - now).days
        if days < 0:
            expired.append(f"{wid} (expired {-days}d ago, owner={w.get('owner')})")
        elif days <= 14:
            upcoming.append(f"{wid} (expires in {days}d, owner={w.get('owner')})")

    for u in upcoming:
        print(f"::warning::Waiver expiring soon: {u}")

    if expired:
        for e in expired:
            print(f"::error::Expired waiver still present: {e}")
        print(f"\n{len(expired)} expired waiver(s) must be renewed or removed.")
        return 1

    print("All waivers are current.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
