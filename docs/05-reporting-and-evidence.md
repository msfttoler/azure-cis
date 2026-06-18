# 05 — Reporting & Evidence

One normalized report drives every output: Security-tab alerts, JUnit, the HTML
dashboard, the PR comment, the gate, and an attested evidence bundle.

## 1. The normalized schema (`compliance.json`)

```json
{
  "metadata": {
    "environment": "prod",
    "generated_at": "2026-06-12T14:00:00+00:00",
    "planes": ["control-plane", "guest-os"],
    "subscription_id": "…"
  },
  "summary": {
    "total": 412, "passed": 360, "failed": 31, "waived": 6, "errored": 15,
    "score": 92.1,
    "by_severity": {"critical": {"total": 8, "failed": 1}, "...": {}},
    "by_plane":    {"control-plane": {"passed": 9, "failed": 2, "...": 0}}
  },
  "findings": [
    {
      "id": "CIS-Azure-6.1",
      "title": "No inbound RDP from Internet",
      "severity": "critical",
      "cis_ref": "6.1",
      "plane": "control-plane",
      "profile": "azure",
      "target": "sub-prod: nsg-web",
      "status": "fail",            // pass | fail | error | waived
      "remediation": "Restrict source ranges …",
      "details": "1 offending resource(s)"
    }
  ]
}
```

Every finding from **both planes** lands in the same `findings[]` array with the
same keys, which is what makes a single score and a single gate possible.

## 2. How each raw input is normalized (`merge_reports.py`)

| Source | Detected by | Mapping |
| --- | --- | --- |
| Control plane | top-level `"plane": "control-plane"` | `passed→pass`, `errored→error`, else `fail`; offenders → `target`/`details` |
| Guest OS (goss) | a `results[]` list of goss checks | `successful→pass` else `fail`; id from `meta.lockdown-id`/`title`; host from filename |

Robustness built in:
- Unparseable/unknown JSON files are **skipped with a warning**, never fatal.
- Findings are **de-duplicated** by `(plane, id, target)`, preferring the worst
  status (so a fail is never masked by a duplicate pass).

## 3. Scoring model

```
score = passed / (passed + failed) × 100
```

- **Waived** findings are excluded from the denominator — accepted, time-boxed
  risk should not depress the score *or* inflate it.
- **Errored** findings (e.g., an `AuthorizationFailed` on a query) are excluded
  from the score but counted and surfaced separately. An error is *inconclusive*,
  never an implicit pass — and it **fails the gate by default** (see below).
- **No evidence** — if a run produces zero conclusive findings (nothing assessed),
  the score is **0%, not 100%**, and `summary.no_evidence` is set so the gate
  fails. “We couldn’t check anything” is never reported as perfect compliance.

## 4. Gating model (`compliance_gate.py`)

The gate fails when **any** of these hold (after waivers):

1. `score < min_score` (per-environment).
2. Any non-waived `fail` with `severity >= fail_on`.
3. Any **errored** (inconclusive) check, unless the environment sets
   `allow_errors: true` (default `false`). Inconclusive evidence — usually an RBAC
   gap or API error — must be fixed, not silently passed.
4. **No evidence** at all (`summary.no_evidence`).
5. Any environment **must-pass control** failed (e.g. `prod` requires the
   internet-facing RDP/SSH controls to pass unconditionally).

Precedence for thresholds: **workflow input** (CLI) > `thresholds.yaml`
environment block > `thresholds.yaml` default.

The gate **step** never fails the build itself — it writes `gate_passed` and
`overall_score` outputs. A separate **enforce** step fails the run only when
`report_only == false`, so observability-only environments (`dev`) surface
everything without blocking.

| env | min_score | fail_on | allow_errors | report_only | must_pass |
| --- | --- | --- | --- | --- | --- |
| dev | 70 | critical | true | **true** | – |
| test | 80 | high | false | false | – |
| prod | 90 | high | false | false | RDP/SSH internet controls |

## 5. Outputs

### SARIF → Security tab (`goss_to_sarif.py`)
- One **rule** per unique control id; one **result** per failed/errored finding
  (passes/waivers are not alerts).
- `security-severity` (0–10) drives alert ordering; `level` maps
  critical/high→`error`, medium→`warning`, low/none→`note`.
- Stable `partialFingerprints` so an unchanged finding stays the *same* alert
  across runs (history, “fixed” detection).
- Anchored to a real repo file so the alert renders with a location.
- Uploaded per environment via `category: cis-<env>` so dev/test/prod alerts
  don’t collide.

### JUnit (`to_junit.py`)
One `<testsuite>` per plane; `<failure>`/`<error>`/`<skipped>` for
fail/error/waived. Feeds test-reporter actions and check annotations.

### HTML dashboard (`render_html.py`)
Self-contained `index.html` (score cards, severity table, open-findings table)
plus a Markdown **job summary** (rendered on the run page) and **`pr-comment.md`**.

### PR comment
The report job upserts a single comment (marker-based) so each push updates one
comment instead of spamming the PR.

### Attested evidence bundle
`actions/attest-build-provenance` attests `compliance.json`, producing a
verifiable, tamper-evident provenance record. The whole `report/` folder is
uploaded as an artifact with `retention-days` up to 365 for audit retention.

## 6. Waivers (`config/waivers.yaml`)

Time-boxed, owned exceptions:

```yaml
waivers:
  - id: "CIS-Azure-3.7"
    target: "stlegacypublicsite"   # optional substring match
    plane: control-plane            # optional
    reason: "Legacy public site; migration tracked in WI-4821"
    owner: "platform-security@contoso.com"
    expires: "2026-08-01"
```

- A matching, **unexpired** waiver flips a `fail` to `waived` (reported, not
  gated).
- `check_waivers.py` runs in pre-flight and **fails the build** if any waiver is
  expired (and warns ≤14 days out) — there are no perpetual exceptions.

## 7. Trend & drift tracking

- **Security tab history** — stable fingerprints mean an alert’s open/closed
  timeline *is* the trend line per control.
- **Retained artifacts** — `cis-evidence-<env>` bundles (up to 1 year) provide
  point-in-time proof for auditors.
- **Optional sink** — push `compliance.json` to Log Analytics / a storage account
  for long-term dashboards (Workbooks/Grafana). Hook it into the report job’s
  upload step.
