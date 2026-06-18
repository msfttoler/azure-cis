#!/usr/bin/env python3
"""Render the normalized compliance report as JUnit XML.

One <testsuite> per plane; one <testcase> per finding. Failures map to
<failure>, errors to <error>, waived to <skipped>. Useful for test-reporter
actions and for surfacing compliance as checks alongside unit tests.
"""
from __future__ import annotations

import argparse
import sys
from xml.etree.ElementTree import Element, ElementTree, SubElement

from _common import load_json


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    report = load_json(args.input)
    findings = report.get("findings", [])

    by_plane: dict[str, list[dict]] = {}
    for f in findings:
        by_plane.setdefault(f.get("plane", "unknown"), []).append(f)

    suites = Element("testsuites")
    for plane, items in sorted(by_plane.items()):
        failures = sum(1 for f in items if f["status"] == "fail")
        errors = sum(1 for f in items if f["status"] == "error")
        skipped = sum(1 for f in items if f["status"] == "waived")
        suite = SubElement(suites, "testsuite", {
            "name": f"cis-{plane}",
            "tests": str(len(items)),
            "failures": str(failures),
            "errors": str(errors),
            "skipped": str(skipped),
        })
        for f in items:
            case = SubElement(suite, "testcase", {
                "classname": f"{plane}.{f.get('profile', '')}",
                "name": f"{f.get('id')} {f.get('title', '')}"[:200],
            })
            detail = (f"target={f.get('target', '')} severity={f.get('severity', '')} "
                      f"remediation={f.get('remediation', '')}")
            if f["status"] == "fail":
                SubElement(case, "failure", {"message": f.get("title", "")[:200]}).text = detail
            elif f["status"] == "error":
                SubElement(case, "error", {"message": f.get("details", "")[:200]}).text = detail
            elif f["status"] == "waived":
                SubElement(case, "skipped", {"message": "waived"}).text = detail

    ElementTree(suites).write(args.out, encoding="utf-8", xml_declaration=True)
    print(f"Wrote JUnit report ({len(findings)} cases) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
