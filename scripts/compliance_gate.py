#!/usr/bin/env python3
"""Evaluate the compliance gate and publish its verdict to $GITHUB_OUTPUT.

The gate FAILS when any of these hold (after waivers):
  * overall score < effective min_score
  * any non-waived failed finding has severity >= effective fail_on
  * any environment-mandated must_pass control failed

This script never exits non-zero itself — it records `gate_passed` and
`overall_score`; the workflow's dedicated enforce step decides whether to fail
the build (so report-only environments can observe without blocking).
"""
from __future__ import annotations

import argparse
import sys

from _common import github_output, load_json, load_yaml, sev_rank


def _resolve(thresholds: dict, env: str, cli_min: float, cli_fail_on: str):
    default = thresholds.get("default", {})
    env_cfg = (thresholds.get("environments") or {}).get(env, {})
    # CLI (workflow input) wins; then env file; then default.
    min_score = cli_min if cli_min is not None else env_cfg.get(
        "min_score", default.get("min_score", 80))
    fail_on = cli_fail_on or env_cfg.get("fail_on", default.get("fail_on", "high"))
    must_pass = env_cfg.get("must_pass_controls", []) or []
    # Inconclusive (errored) checks block by default; opt out per environment.
    allow_errors = bool(env_cfg.get("allow_errors", default.get("allow_errors", False)))
    return float(min_score), fail_on, must_pass, allow_errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--thresholds", required=True)
    ap.add_argument("--environment", required=True)
    ap.add_argument("--min-score", type=float, default=None)
    ap.add_argument("--fail-on", default=None)
    ap.add_argument("--report-only", default="false")
    ap.add_argument("--github-output", default=None)
    args = ap.parse_args()

    report = load_json(args.input)
    thresholds = load_yaml(args.thresholds) or {}
    min_score, fail_on, must_pass, allow_errors = _resolve(
        thresholds, args.environment, args.min_score, args.fail_on)
    report_only = str(args.report_only).lower() == "true"

    summary = report["summary"]
    findings = report["findings"]
    score = float(summary["score"])
    reasons: list[str] = []

    # No conclusive evidence is a failure, not a perfect score.
    if summary.get("no_evidence"):
        reasons.append("no conclusive findings were produced (no evidence)")

    if score < min_score:
        reasons.append(f"score {score}% < required {min_score}%")

    if fail_on and fail_on != "none":
        threshold = sev_rank(fail_on)
        blocking = [f for f in findings
                    if f["status"] == "fail" and sev_rank(f.get("severity", "medium")) >= threshold]
        if blocking:
            reasons.append(f"{len(blocking)} non-waived finding(s) at severity >= {fail_on}")

    # Inconclusive checks (RBAC gaps, API/CLI errors) must not silently pass.
    errored = int(summary.get("errored", 0))
    if errored and not allow_errors:
        reasons.append(f"{errored} inconclusive (errored) check(s); fix access or set allow_errors")

    failed_must_pass = [f["id"] for f in findings
                        if f["status"] == "fail" and str(f["id"]) in set(map(str, must_pass))]
    if failed_must_pass:
        reasons.append(f"must-pass control(s) failed: {sorted(set(failed_must_pass))}")

    gate_passed = len(reasons) == 0

    print(f"=== Compliance gate [{args.environment}] ===")
    print(f"score={score}% (min {min_score}%), fail_on={fail_on}, "
          f"allow_errors={allow_errors}, report_only={report_only}")
    if reasons:
        for r in reasons:
            print(f"::error::GATE FAIL: {r}")
    else:
        print("GATE PASS: all thresholds met.")

    github_output(args.github_output, {
        "overall_score": str(score),
        "gate_passed": "true" if gate_passed else "false",
        "report_only": "true" if report_only else "false",
        "fail_reasons": "; ".join(reasons) if reasons else "none",
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
