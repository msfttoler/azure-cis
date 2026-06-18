#!/usr/bin/env python3
"""Build the guest-OS audit matrix from a dynamic-inventory snapshot.

Reads ``ansible-inventory --list`` JSON, finds ``cis_profile_*`` groups that
both contain hosts and are known in benchmarks.yaml, and emits:

  profiles=<json-array-of-profile-shortnames>
  host_count=<int>

to ``$GITHUB_OUTPUT`` so the reusable workflow can fan out one matrix leg per
OS profile and skip the guest-OS job entirely when nothing is in scope.
"""
from __future__ import annotations

import argparse
import json
import sys

from _common import github_output, load_json, load_yaml

GROUP_PREFIX = "cis_profile_"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--inventory", required=True, help="ansible-inventory --list JSON")
    ap.add_argument("--benchmarks", required=True)
    ap.add_argument("--github-output", default=None)
    args = ap.parse_args()

    inventory = load_json(args.inventory)
    known = set((load_yaml(args.benchmarks) or {}).get("profiles", {}).keys())

    profiles: list[str] = []
    hosts: set[str] = set()
    for group, body in inventory.items():
        if group == "_meta" or not group.startswith(GROUP_PREFIX):
            continue
        shortname = group[len(GROUP_PREFIX):]
        group_hosts = body.get("hosts", []) if isinstance(body, dict) else []
        if shortname in known and group_hosts:
            profiles.append(shortname)
            hosts.update(group_hosts)
        elif group_hosts and shortname not in known:
            print(f"::warning::Inventory group '{group}' has hosts but no benchmark "
                  f"profile '{shortname}' in benchmarks.yaml — skipping.")

    profiles = sorted(set(profiles))
    github_output(args.github_output, {
        "profiles": json.dumps(profiles),
        "host_count": str(len(hosts)),
    })
    print(f"Discovered {len(hosts)} in-scope host(s) across profiles: {profiles or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
