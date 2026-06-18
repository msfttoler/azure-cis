#!/usr/bin/env python3
"""Validate the benchmark, thresholds and waivers config files parse + are sane.

Run in pre-flight so a malformed config fails fast with a clear message rather
than midway through an audit.
"""
from __future__ import annotations

import argparse
import sys

from _common import SEVERITIES, load_yaml, parse_date, safe_az_command


def _err(msg: str, errors: list[str]) -> None:
    errors.append(msg)


def validate_controls(path: str, errors: list[str]) -> None:
    """Validate the control-plane controls file + enforce the command allowlist."""
    data = load_yaml(path) or {}
    controls = data.get("controls")
    if not isinstance(controls, list) or not controls:
        _err(f"{path}: 'controls' must be a non-empty list", errors)
        return
    seen: set[str] = set()
    for i, c in enumerate(controls):
        cid = c.get("id", f"#{i}")
        if not c.get("id"):
            _err(f"{path}: control #{i} missing 'id'", errors)
        if cid in seen:
            _err(f"{path}: duplicate control id '{cid}'", errors)
        seen.add(cid)
        if not c.get("title"):
            _err(f"{path}: control '{cid}' missing 'title'", errors)
        if (c.get("severity") or "medium").lower() not in SEVERITIES:
            _err(f"{path}: control '{cid}' severity '{c.get('severity')}' invalid", errors)
        ok, reason = safe_az_command(c.get("command"))
        if not ok:
            _err(f"{path}: control '{cid}' command rejected by allowlist: {reason}", errors)


def validate_benchmarks(path: str, errors: list[str]) -> None:
    data = load_yaml(path) or {}
    profiles = data.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        _err(f"{path}: 'profiles' must be a non-empty mapping", errors)
        return
    for name, prof in profiles.items():
        for key in ("role", "benchmark_version", "inventory_group", "audit_conf_source"):
            if not prof.get(key):
                _err(f"{path}: profile '{name}' missing '{key}'", errors)


def validate_thresholds(path: str, errors: list[str]) -> None:
    data = load_yaml(path) or {}
    default = data.get("default", {})
    if "min_score" not in default or "fail_on" not in default:
        _err(f"{path}: 'default' must define min_score and fail_on", errors)
    for env, cfg in (data.get("environments") or {}).items():
        fail_on = cfg.get("fail_on", default.get("fail_on"))
        if fail_on not in SEVERITIES:
            _err(f"{path}: env '{env}' fail_on '{fail_on}' not in {SEVERITIES}", errors)
        score = cfg.get("min_score", default.get("min_score"))
        if not isinstance(score, (int, float)) or not 0 <= score <= 100:
            _err(f"{path}: env '{env}' min_score must be 0-100", errors)


def validate_waivers(path: str, errors: list[str]) -> None:
    data = load_yaml(path) or {}
    for i, w in enumerate(data.get("waivers") or []):
        for key in ("id", "reason", "owner", "expires"):
            if not w.get(key):
                _err(f"{path}: waiver #{i} missing '{key}'", errors)
        if w.get("expires"):
            try:
                parse_date(w["expires"])
            except ValueError:
                _err(f"{path}: waiver '{w.get('id')}' expires must be YYYY-MM-DD", errors)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--benchmarks", required=True)
    ap.add_argument("--thresholds", required=True)
    ap.add_argument("--waivers", required=True)
    ap.add_argument("--controls", required=False, default=None)
    args = ap.parse_args()

    errors: list[str] = []
    validate_benchmarks(args.benchmarks, errors)
    validate_thresholds(args.thresholds, errors)
    validate_waivers(args.waivers, errors)
    if args.controls:
        validate_controls(args.controls, errors)

    if errors:
        for e in errors:
            print(f"::error::{e}")
        print(f"Config validation FAILED with {len(errors)} error(s).")
        return 1
    print("Config validation passed: benchmarks, thresholds, waivers OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
