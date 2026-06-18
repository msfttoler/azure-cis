#!/usr/bin/env python3
"""Merge raw audit evidence into one normalized compliance report.

Inputs (any depth under --input):
  * control-plane JSON  — our azure-controlplane-audit.yml output
                          (identified by top-level "plane" == "control-plane").
  * guest-OS goss JSON  — ansible-lockdown audit output fetched per host
                          (identified by a "results" list of goss checks).

Output: a single compliance.json with metadata, normalized findings and a
post-waiver summary/score. Unknown/unparseable files are skipped with a warning
so a single bad artifact never sinks the whole report.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import sys
from typing import Any

from _common import apply_waivers, compute_summary, load_yaml, write_json

CONTROL_PLANE_FILE_HINTS = ("controlplane-results.json",)


def _profile_from_name(name: str) -> str:
    lowered = name.lower()
    for token in ("rhel9", "ubuntu22", "windows2022", "windows", "ubuntu", "rhel"):
        if token in lowered:
            return token
    return "guest-os"


def parse_control_plane(obj: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    sub = obj.get("subscription_name") or obj.get("subscription_id") or "subscription"
    for r in obj.get("results", []):
        if r.get("errored"):
            status = "error"
        elif r.get("passed"):
            status = "pass"
        else:
            status = "fail"
        offenders = r.get("offenders") or []
        target = sub if status != "fail" else f"{sub}: " + ", ".join(
            str(o.get("name", o)) for o in offenders[:5]
        )
        findings.append({
            "id": r.get("id"),
            "title": r.get("title", r.get("id")),
            "severity": (r.get("severity") or "medium").lower(),
            "cis_ref": r.get("cis_ref", ""),
            "plane": "control-plane",
            "profile": "azure",
            "target": target,
            "status": status,
            "remediation": r.get("remediation", ""),
            "details": (r.get("error") if status == "error"
                        else f"{r.get('offender_count', len(offenders))} offending resource(s)"),
        })
    return findings


def parse_goss(obj: dict[str, Any], source_name: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    host = _profile_from_name(source_name)
    target = os.path.splitext(os.path.basename(source_name))[0]
    for r in obj.get("results", []):
        meta = r.get("meta") or {}
        check_id = (meta.get("lockdown-id") or meta.get("id")
                    or r.get("title") or r.get("resource-id") or "unknown")
        status = "pass" if r.get("successful") else "fail"
        findings.append({
            "id": str(check_id),
            "title": str(r.get("title") or r.get("resource-id") or check_id),
            # ansible-lockdown goss content does not carry CIS severity; default
            # to medium and enrich later via a severity map if desired.
            "severity": "medium",
            "cis_ref": str(meta.get("cis-id", "")),
            "plane": "guest-os",
            "profile": host,
            "target": target,
            "status": status,
            "remediation": str(r.get("summary-line") or ""),
            "details": f"{r.get('resource-type', '')}:{r.get('resource-id', '')} "
                       f"{r.get('property', '')}".strip(),
        })
    return findings


def is_goss(obj: Any) -> bool:
    return (
        isinstance(obj, dict)
        and isinstance(obj.get("results"), list)
        and (("summary" in obj) or any(
            isinstance(r, dict) and "resource-type" in r for r in obj["results"]
        ))
    )


def dedupe(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep one finding per (plane,id,target); prefer fail > error > pass."""
    rank = {"fail": 3, "error": 2, "pass": 1, "waived": 0}
    best: dict[tuple, dict[str, Any]] = {}
    for f in findings:
        key = (f["plane"], f["id"], f["target"])
        if key not in best or rank.get(f["status"], 0) > rank.get(best[key]["status"], 0):
            best[key] = f
    return list(best.values())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, help="directory of raw result artifacts")
    ap.add_argument("--benchmarks", required=True)
    ap.add_argument("--waivers", required=True)
    ap.add_argument("--environment", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    findings: list[dict[str, Any]] = []
    planes: set[str] = set()
    metadata_extra: dict[str, Any] = {}

    for path in sorted(glob.glob(os.path.join(args.input, "**", "*.json"), recursive=True)):
        try:
            with open(path, encoding="utf-8") as fh:
                obj = json.load(fh)
        except (json.JSONDecodeError, OSError) as exc:
            print(f"::warning::Skipping unreadable JSON {path}: {exc}")
            continue

        if isinstance(obj, dict) and obj.get("plane") == "control-plane":
            findings += parse_control_plane(obj)
            planes.add("control-plane")
            metadata_extra["subscription_id"] = obj.get("subscription_id")
            metadata_extra["control_plane_benchmark"] = obj.get("benchmark_version")
        elif is_goss(obj):
            findings += parse_goss(obj, path)
            planes.add("guest-os")
        else:
            print(f"::warning::Unrecognized result file (skipped): {path}")

    findings = dedupe(findings)

    waivers = (load_yaml(args.waivers) or {}).get("waivers", [])
    apply_waivers(findings, waivers)

    report = {
        "metadata": {
            "environment": args.environment,
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "planes": sorted(planes),
            **metadata_extra,
        },
        "summary": compute_summary(findings),
        "findings": findings,
    }
    write_json(args.out, report)

    s = report["summary"]
    print(f"Merged {s['total']} findings "
          f"(pass={s['passed']} fail={s['failed']} waived={s['waived']} "
          f"error={s['errored']}) score={s['score']}% -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
