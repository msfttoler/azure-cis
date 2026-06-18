#!/usr/bin/env python3
"""Convert the normalized compliance report into SARIF 2.1.0 for code scanning.

Only failed and errored findings become SARIF results (waived/passed are not
alerts). Each unique control id becomes a rule with a security-severity score so
GitHub orders alerts correctly. Results are anchored to a config file so they
render in the Security tab with a stable location + fingerprint.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from typing import Any

from _common import SECURITY_SEVERITY, load_json, sev_rank, write_json

TOOL_URI = "https://github.com/ansible-lockdown"

# Where alerts are anchored per plane (a real file in the repo so it renders).
ANCHOR = {
    "control-plane": "config/cis-azure-controls.yaml",
    "guest-os": "config/benchmarks.yaml",
}


def level_for(severity: str) -> str:
    return {0: "note", 1: "note", 2: "warning", 3: "error", 4: "error"}[sev_rank(severity)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    report = load_json(args.input)
    findings: list[dict[str, Any]] = report.get("findings", [])

    rules: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for f in findings:
        if f["status"] not in ("fail", "error"):
            continue
        rid = str(f["id"])
        sev = (f.get("severity") or "medium").lower()
        if rid not in rules:
            rules[rid] = {
                "id": rid,
                "name": rid.replace(".", "_").replace("-", "_"),
                "shortDescription": {"text": f.get("title", rid)[:120]},
                "fullDescription": {"text": f.get("title", rid)},
                "helpUri": TOOL_URI,
                "help": {"text": f.get("remediation") or "See CIS benchmark guidance."},
                "defaultConfiguration": {"level": level_for(sev)},
                "properties": {
                    "security-severity": SECURITY_SEVERITY.get(sev, "5.5"),
                    "tags": ["security", "compliance", "cis", f["plane"]],
                    "cis_ref": f.get("cis_ref", ""),
                },
            }
        anchor = ANCHOR.get(f["plane"], "config/benchmarks.yaml")
        msg = (f"[{f['plane']}] {f.get('title', rid)} — target: {f.get('target', 'n/a')}. "
               f"{('Remediation: ' + f['remediation']) if f.get('remediation') else ''}").strip()
        fingerprint = hashlib.sha256(
            f"{rid}|{f['plane']}|{f.get('target', '')}".encode()
        ).hexdigest()
        results.append({
            "ruleId": rid,
            "level": "error" if f["status"] == "fail" and sev_rank(sev) >= 3 else level_for(sev),
            "message": {"text": msg},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": anchor},
                    "region": {"startLine": 1},
                }
            }],
            "partialFingerprints": {"cisAuditFingerprint/v1": fingerprint},
        })

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "AzureCISAudit",
                "informationUri": TOOL_URI,
                "version": "1.0.0",
                "rules": list(rules.values()),
            }},
            "results": results,
        }],
    }
    write_json(args.out, sarif)
    print(f"Wrote SARIF with {len(rules)} rule(s) and {len(results)} result(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
