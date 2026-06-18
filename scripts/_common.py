"""Shared helpers for the CIS audit reporting + gating scripts.

All scripts import this module (they run as ``python3 scripts/<name>.py`` so the
``scripts`` directory is on ``sys.path``). Only PyYAML is required beyond the
standard library; it is always present once Ansible is installed.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import shlex
import sys
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - surfaced clearly in CI
    sys.stderr.write("PyYAML is required (installed with ansible-core).\n")
    raise

# Ordered from least to most severe. Index == rank.
SEVERITIES: list[str] = ["none", "low", "medium", "high", "critical"]

# security-severity scores surfaced to GitHub code scanning (0-10 scale).
SECURITY_SEVERITY: dict[str, str] = {
    "none": "0.0",
    "low": "3.0",
    "medium": "5.5",
    "high": "8.0",
    "critical": "9.5",
}


def sev_rank(severity: str) -> int:
    """Return the numeric rank of a severity string (unknown -> medium)."""
    try:
        return SEVERITIES.index((severity or "medium").lower())
    except ValueError:
        return SEVERITIES.index("medium")


def load_yaml(path: str) -> Any:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_json(path: str) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str, data: Any) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=False)
        fh.write("\n")


def today() -> _dt.date:
    return _dt.date.today()


def parse_date(value: str) -> _dt.date:
    """Parse an ISO ``YYYY-MM-DD`` date, raising ValueError on bad input."""
    return _dt.datetime.strptime(str(value), "%Y-%m-%d").date()


# Verbs that mutate Azure state — never allowed in a read-only audit control.
_MUTATING_VERBS = {
    "create", "delete", "update", "set", "purge", "remove", "add", "start",
    "stop", "restart", "deallocate", "run-command", "invoke", "reset",
    "regenerate", "import", "upload", "generate-sas", "login", "logout",
    "wait", "exec", "ssh", "rsh",
}

# Positive allowlist: the az *action verb* must match one of these read-only
# patterns. This (not a denylist) is what makes the engine safe — e.g. it
# rejects `az rest`, `az ... create`, etc. by construction.
_READ_ACTION_RE = re.compile(r"^(list|show|get|check|export|describe)(-[a-z0-9-]+)?$")

# Read verbs that nonetheless expose secret material — disallowed in an audit.
_SENSITIVE_ACTIONS = {
    "list-keys", "show-connection-string", "list-connection-strings",
    "get-secret", "list-secrets", "show-secret", "get-keys", "list-sas",
}

# Top-level az groups that can issue arbitrary operations — never allowed.
_FORBIDDEN_GROUPS = {"rest", "invoke", "interactive"}


def safe_az_command(cmd: Any) -> tuple[bool, str]:
    """Return (ok, reason) for a control-plane command.

    Hardening: control definitions are data and may be edited in a PR, so the
    engine must not let them become arbitrary shell or arbitrary Azure calls.
    A command is safe only if:
      * it is a string with no newlines and balanced quotes;
      * it begins with ``az`` and its top-level group is not ``rest``/``invoke``;
      * it contains NO unquoted shell operators (``; | & < >``) and no command
        substitution (`` ` ``, ``$(``, ``${``) outside single quotes;
      * none of its (quote-aware) tokens is a state-mutating az verb; and
      * its **action verb** matches the read-only allowlist (list/show/get/
        check/export/describe) and is not a secret-exposing verb.

    JMESPath ``||`` / ``&&`` and ``'literals'`` live *inside* the double-quoted
    ``--query`` argument and are therefore not treated as shell operators.
    """
    if not isinstance(cmd, str):
        return False, "command must be a string"
    if "\n" in cmd or "\r" in cmd:
        return False, "command must be a single line"

    in_single = in_double = False
    i, n = 0, len(cmd)
    while i < n:
        c = cmd[i]
        if c == "'" and not in_double:
            in_single = not in_single
        elif c == '"' and not in_single:
            in_double = not in_double
        elif c == "`" and not in_single:
            return False, "backtick command substitution is not allowed"
        elif c == "$" and not in_single and i + 1 < n and cmd[i + 1] in "({":
            return False, "$()/${} substitution is not allowed"
        elif c in ";|&<>" and not in_single and not in_double:
            return False, f"unquoted shell operator '{c}' is not allowed"
        i += 1
    if in_single or in_double:
        return False, "unbalanced quotes"

    try:
        tokens = shlex.split(cmd)
    except ValueError as exc:
        return False, f"unparseable command: {exc}"
    if not tokens or tokens[0] != "az":
        return False, "command must start with 'az'"
    if len(tokens) >= 2 and tokens[1].lower() in _FORBIDDEN_GROUPS:
        return False, f"'az {tokens[1]}' can issue arbitrary operations and is not allowed"
    for tok in tokens[1:]:
        if tok.lower() in _MUTATING_VERBS:
            return False, f"mutating verb '{tok}' is not allowed in a read-only audit"

    # The action verb is the last subcommand token before the first option.
    action = None
    for tok in tokens[1:]:
        if tok.startswith("-"):
            break
        action = tok
    if action is None:
        return False, "no az action verb found"
    if action.lower() in _SENSITIVE_ACTIONS:
        return False, f"action '{action}' may expose secrets and is not allowed"
    if not _READ_ACTION_RE.match(action.lower()):
        return False, f"action '{action}' is not an allowed read-only verb"
    return True, "ok"


def github_output(github_output_path: str | None, pairs: dict[str, str]) -> None:
    """Append ``key=value`` pairs to ``$GITHUB_OUTPUT`` (and echo for logs)."""
    lines = [f"{k}={v}" for k, v in pairs.items()]
    for line in lines:
        print(f"::notice::{line}")
    if github_output_path:
        with open(github_output_path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def waiver_applies(finding: dict[str, Any], waiver: dict[str, Any]) -> bool:
    """True when an (unexpired) waiver matches a finding.

    Matching is by control ``id`` plus optional ``plane`` and ``target``
    substring. Expiry is enforced here so expired waivers never suppress.
    """
    if str(waiver.get("id")) != str(finding.get("id")):
        return False
    if waiver.get("plane") and waiver["plane"] != finding.get("plane"):
        return False
    target = waiver.get("target")
    if target and target.lower() not in str(finding.get("target", "")).lower():
        return False
    expires = waiver.get("expires")
    if expires:
        try:
            if parse_date(expires) < today():
                return False  # expired -> does not apply
        except ValueError:
            return False
    return True


def apply_waivers(findings: list[dict[str, Any]], waivers: list[dict[str, Any]]) -> None:
    """Mark failed findings as ``waived`` in place when a waiver matches."""
    for finding in findings:
        if finding.get("status") != "fail":
            continue
        for waiver in waivers or []:
            if waiver_applies(finding, waiver):
                finding["status"] = "waived"
                finding["waiver"] = {
                    "owner": waiver.get("owner"),
                    "reason": waiver.get("reason"),
                    "expires": waiver.get("expires"),
                }
                break


def compute_summary(findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate counts + the overall compliance score.

    Score = passed / (passed + failed) * 100, where waived and errored
    findings are excluded from the denominator (waived == accepted risk,
    errored == inconclusive and surfaced separately).
    """
    passed = sum(1 for f in findings if f["status"] == "pass")
    failed = sum(1 for f in findings if f["status"] == "fail")
    waived = sum(1 for f in findings if f["status"] == "waived")
    errored = sum(1 for f in findings if f["status"] == "error")
    assessed = passed + failed
    score = round(100.0 * passed / assessed, 1) if assessed else 0.0
    # No conclusive findings at all is NOT compliance — flag it so the gate can
    # fail instead of reporting a misleading 100%.
    no_evidence = (len(findings) == 0) or (assessed == 0)

    by_severity: dict[str, dict[str, int]] = {
        s: {"total": 0, "failed": 0} for s in SEVERITIES
    }
    by_plane: dict[str, dict[str, int]] = {}
    for f in findings:
        sev = (f.get("severity") or "medium").lower()
        by_severity.setdefault(sev, {"total": 0, "failed": 0})
        by_severity[sev]["total"] += 1
        if f["status"] == "fail":
            by_severity[sev]["failed"] += 1
        plane = f.get("plane", "unknown")
        bucket = by_plane.setdefault(
            plane, {"passed": 0, "failed": 0, "waived": 0, "error": 0}
        )
        key = f["status"] if f["status"] in bucket else "error"
        bucket[key] += 1

    return {
        "total": len(findings),
        "passed": passed,
        "failed": failed,
        "waived": waived,
        "errored": errored,
        "assessed": assessed,
        "no_evidence": no_evidence,
        "score": score,
        "by_severity": by_severity,
        "by_plane": by_plane,
    }
