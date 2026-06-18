# 08 — Operations Runbook

Day-2 operations: running, triaging, troubleshooting, and the remediation
companion.

## 1. Routine operation

| Cadence | What | Where |
| --- | --- | --- |
| Nightly 06:00 UTC | Full audit, all envs (`cis-audit-scheduled.yml`) | Actions → CIS Audit • Scheduled |
| On PR | Lint + live `test` posture (`cis-audit-pr.yml`) | PR checks + comment |
| Ad-hoc | Targeted run (`cis-audit-dispatch.yml`) | Actions → Run workflow |
| As needed | (Re)deploy runners (`runner-scale-set.yml`) | Actions → Ops • Runner Scale Set |

Where to look after a run:
- **Security tab** → code scanning, category `cis-<env>` — open findings + history.
- **Run page → Summary** — score, severity table, top findings.
- **Artifacts** → `cis-evidence-<env>` — full `compliance.json`, HTML, SARIF, JUnit.

## 2. Triage flow

```
Gate failed?
 ├─ Score < min?            → open evidence bundle, sort findings by severity
 ├─ Severity block?         → Security tab, filter level:error, address criticals
 ├─ Must-pass failed?       → that control is non-negotiable; fix or formal waiver
 └─ Many "errored"?         → NOT real failures — usually a permissions/transport
                              gap on the auditor. Fix RBAC, re-run. (See §4.)
```

Decide per finding: **fix**, or **waive** (time-boxed, owned — never silently
ignore). Waivers go in `config/waivers.yaml` via PR.

## 3. Adding a waiver

```yaml
# config/waivers.yaml
- id: "CIS-Azure-3.8"
  target: "stdiagweu"          # optional: match a specific resource/host
  plane: control-plane
  reason: "Diagnostics SA must allow trusted Azure services; compensating: PE + firewall"
  owner: "you@contoso.com"
  approved_by: "platform-security"
  created: "2026-06-12"
  expires: "2026-09-12"         # REQUIRED; pre-flight fails when expired
```

Open a PR → the PR gate lints + re-checks posture → merge. The next run reports
the finding as `waived` (visible, not gated).

## 4. Troubleshooting matrix

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `discover` fails at `ansible-inventory` | azcollection SDK missing / not logged in | Confirm `setup-ansible` ran; check OIDC login step; `az account show` |
| Inventory returns 0 hosts | VMs not tagged | Tag `cis_scan=true` + `cis_profile=<…>`; re-run |
| guest-OS job stuck/queued | No runner with matching labels | Run `runner-scale-set.yml upgrade`; verify labels `cis-audit,<env>` |
| guest-OS SSH timeouts | NSG blocks runner subnet; wrong key | Allow 22 from runner subnet; check `kv-cis-<env>` secret |
| Many control-plane `errored` | Auditor lacks read RBAC | Grant `Reader`/`Security Reader` on the subscription |
| SARIF upload 403 | Missing `security-events: write` | Already set on `report`; check org code-scanning enablement |
| Gate fails only on `dev` | `report_only:true` should prevent build failure | Confirm dev matrix entry sets `report_only: true` |
| PR posture job skipped | PR is from a fork | Expected (fork-safety); lint still runs |
| `az` query returns unexpected field | az CLI version drift | Validate property names vs `az version`; adjust control |

## 5. Interpreting `errored` vs `failed`

- **failed** = the control evaluated and the resource is non-compliant. Act on it.
- **errored** = the check could not complete (permissions, transport, API). It is
  **inconclusive**, excluded from the score, and must be investigated — an errored
  critical control is an operational incident, not a pass.

## 6. The remediation companion (deliberately separate)

This system **audits only**. Remediation is a distinct, higher-privilege,
change-controlled pipeline. Recommended pattern:

1. Audit produces findings (here).
2. A separate workflow, gated by environment approval + change ticket, runs the
   **same ansible-lockdown roles with `audit_only=false`** scoped to specific
   tags/hosts, in a maintenance window.
3. Re-run the audit to confirm closure (the SARIF alert auto-resolves via stable
   fingerprint).

Keeping audit and remediation separate preserves the safety guarantee and a clean
separation of duties.

## 7. Disaster recovery / portability

- **Stateless engine.** All state is in the repo (config) + GitHub (secrets,
  environments) + Azure (identity, Key Vault). No database.
- **Rebuild runners:** re-run `runner-scale-set.yml` — pods are ephemeral.
- **Rotate identity:** recreate the federated credential; update Environment
  secrets. No code change.
- **Restore evidence:** download retained `cis-evidence-<env>` artifacts (≤1 yr)
  or your long-term sink (Log Analytics/Storage).

## 8. SLOs / health signals

| Signal | Target | Source |
| --- | --- | --- |
| Nightly audit success rate | ≥ 99% | Actions run history |
| `errored` findings | ~0 sustained | report summary |
| prod score | ≥ 90% and non-decreasing | Security tab / evidence |
| Expired waivers | 0 | pre-flight (`check_waivers.py`) |
| Mean time to acknowledge a critical | < 1 business day | Security tab alert age |

## 9. Capacity & cost levers

- `max-parallel` (matrix) and `maxRunners` (ARC) bound concurrency.
- `minRunners: 0` + spot/autoscale node pool → near-zero idle cost.
- `retention_days` trades storage cost vs. audit retention (365 for prod).
