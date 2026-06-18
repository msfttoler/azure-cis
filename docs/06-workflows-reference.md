# 06 — Workflow Reference

Four workflows + one composite action. The engine is the reusable workflow;
everything else calls it.

```
cis-audit-scheduled.yml ─┐
cis-audit-dispatch.yml  ─┼─► _reusable-cis-audit.yml ─► (setup-ansible composite)
cis-audit-pr.yml        ─┘
runner-scale-set.yml  (ops, standalone)
```

---

## 1. `_reusable-cis-audit.yml` (the engine)

`on: workflow_call`. Jobs: **preflight → discover → {control_plane_audit,
guest_os_audit} → report**.

### Inputs

| Input | Type | Default | Purpose |
| --- | --- | --- | --- |
| `environment` | string | — (req) | GitHub Environment → approvals + scoped secrets |
| `audit_scope` | string | `all` | `all` \| `guest-os` \| `control-plane` |
| `benchmark_level` | string | `level1-server` | ansible-lockdown level tag |
| `target_tags` | string | `""` | extra Ansible tag filter |
| `inventory_tag_filter` | string | `cis_scan=true` | Azure tag selector for scope |
| `runner_labels` | string(JSON) | `["self-hosted","cis-audit"]` | guest-OS `runs-on` |
| `min_score` | number | `80` | gate: minimum overall score |
| `fail_on` | string | `high` | gate: max allowed severity |
| `report_only` | boolean | `false` | observability mode (never fails build) |
| `benchmarks_config` | string | `config/benchmarks.yaml` | profile mapping |
| `thresholds_config` | string | `config/thresholds.yaml` | gating posture |
| `waivers_config` | string | `config/waivers.yaml` | exceptions |
| `ssh_key_vault` | string | `""` | Key Vault holding audit SSH key |
| `ssh_key_secret_name` | string | `cis-audit-ssh-key` | secret name |
| `retention_days` | number | `90` | artifact/evidence retention |

### Secrets

| Secret | Required | Purpose |
| --- | --- | --- |
| `AZURE_CLIENT_ID` / `AZURE_TENANT_ID` / `AZURE_SUBSCRIPTION_ID` | yes | OIDC login |
| `TEAMS_WEBHOOK` | no | regression alert |

### Outputs

| Output | Meaning |
| --- | --- |
| `overall_score` | computed compliance score (%) |
| `gate_passed` | `true`/`false` (real result, independent of `report_only`) |

### Job-by-job

| Job | Runner | Permissions | Does |
| --- | --- | --- | --- |
| **preflight** | hosted | `contents:read` | harden-runner, lint (yamllint/ansible-lint), `validate_config.py`, `check_waivers.py` |
| **discover** | hosted | `id-token:write, contents:read` | OIDC login, `ansible-inventory`, `build_matrix.py`, upload inventory snapshot |
| **control_plane_audit** | hosted | `id-token:write, contents:read` | OIDC login, run `azure-controlplane-audit.yml`, upload results |
| **guest_os_audit** | self-hosted (matrix per profile) | `id-token:write, contents:read` | OIDC login, materialize SSH key, run `site-os-audit.yml` (`audit_only`), scrub key, upload results |
| **report** | hosted | `contents:read, security-events:write, id-token:write, attestations:write, pull-requests:write` | merge → SARIF/JUnit/HTML → gate → upload SARIF → attest → PR comment → notify → enforce |

### Notable mechanics
- `concurrency: cis-audit-<env>-<ref>` with `cancel-in-progress: false` — no two
  audits race the same environment.
- `guest_os_audit.if` skips when `host_count == '0'`; matrix from
  `needs.discover.outputs.profiles`.
- `report.if: always() && needs.discover.result == 'success'` — partial evidence
  is still published if one audit leg fails (`fail-fast: false`).
- Key scrub runs under `if: always()`.

---

## 2. `cis-audit-scheduled.yml`

`on: schedule` (`0 6 * * *`) + `workflow_dispatch`. Matrix over `dev/test/prod`
with escalating posture (dev=observe/L1, test=enforce/L1, prod=enforce/L2@90%).
`secrets: inherit`, `retention_days: 365`.

## 3. `cis-audit-dispatch.yml`

`on: workflow_dispatch` with operator inputs (environment, scope, level, tags,
min_score, fail_on, report_only). For ad-hoc investigations and pre-change
baselines. `min_score` is a string input coerced via `fromJSON`.

## 4. `cis-audit-pr.yml`

`on: pull_request` (paths: `ansible/`, `config/`, `scripts/`, `.github/workflows/`,
`infra/`). Two jobs:
- **lint** — always (fork-safe; no creds): yamllint, ansible-lint, `py_compile`.
- **posture** — only same-repo PRs: calls the engine with
  `audit_scope: control-plane`, `fail_on: critical` against `test`.

`concurrency` cancels superseded PR runs.

## 5. `runner-scale-set.yml` (ops)

`on: workflow_dispatch` (environment, action=upgrade|uninstall, min/max runners).
OIDC login → `az aks get-credentials` → Helm install/upgrade the ARC controller
and the `cis-audit-<env>` runner scale set. The GitHub App private key is mounted
from Key Vault via the AKS Secrets Store CSI driver — never echoed.

## 6. `.github/actions/setup-ansible` (composite)

Pins Python (`3.12`), installs Ansible from `constraints.txt`, installs Galaxy
collections + ansible-lockdown roles from `requirements.yml`, then installs the
azcollection’s own SDK `requirements.txt`. Caches Galaxy content keyed on the
lockfiles. Used by every job that runs Ansible.

## 7. Triggers at a glance

| Workflow | schedule | dispatch | pull_request |
| --- | :--: | :--: | :--: |
| scheduled | ✅ 06:00 UTC | ✅ | – |
| dispatch | – | ✅ | – |
| pr | – | – | ✅ |
| runner-scale-set | – | ✅ | – |

## 8. Customizing

- **Change cadence:** edit the `cron` in `cis-audit-scheduled.yml`.
- **Add an environment:** add a matrix entry + a GitHub Environment + identity.
- **Tighten egress:** flip `harden-runner` `egress-policy` from `audit` to
  `block` once the allowlist (from audit-mode insights) is known.
- **Pin actions to new SHAs:** Dependabot opens the PR; the PR gate validates.
