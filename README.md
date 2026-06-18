# Azure CIS Compliance Auditing with GitHub Actions + Ansible

A production-grade, **read-only** continuous compliance system that audits Azure
infrastructure against the **CIS Benchmarks** using your existing **Ansible**
content, orchestrated entirely by **GitHub Actions**.

It covers two compliance planes:

| Plane | What it checks | Engine | Where it runs |
| --- | --- | --- | --- |
| **Guest OS** | CIS Linux/Windows OS benchmarks *inside* each VM | [ansible-lockdown](https://github.com/ansible-lockdown) roles in `audit_only` mode (goss) | Ephemeral self-hosted runners **inside the VNet** |
| **Control plane** | CIS Microsoft Azure Foundations Benchmark (storage, network, Key Vault, …) | Data-driven `azure.azcollection` / `az` queries | GitHub-hosted runners (ARM API only) |

Results are normalized into one schema and published as **SARIF** (Security tab),
**JUnit**, **HTML**, and an attested **JSON evidence bundle**, then gated against
per-environment thresholds.

> **Read-only by construction.** Every guest-OS run sets `audit_only=true`, so the
> ansible-lockdown roles *evaluate* compliance and never remediate. The control
> plane only issues `*_info` / `list` queries. This system reports; it does not change your cloud.

---

## Repository layout

```
.
├── .github/
│   ├── actions/setup-ansible/      # composite: pinned ansible + galaxy content
│   ├── workflows/
│   │   ├── _reusable-cis-audit.yml  # ← the core engine (workflow_call)
│   │   ├── cis-audit-scheduled.yml  # nightly, per-environment matrix
│   │   ├── cis-audit-dispatch.yml   # on-demand, full operator control
│   │   ├── cis-audit-pr.yml         # PR gate (lint + live posture)
│   │   └── runner-scale-set.yml     # ops: provision ARC ephemeral runners
│   └── dependabot.yml               # keep SHA pins + deps current
├── ansible/
│   ├── ansible.cfg                  # control-node config (read-only tuned)
│   ├── constraints.txt              # pinned pip tooling
│   ├── requirements.yml             # pinned collections + ansible-lockdown roles
│   ├── inventories/
│   │   ├── azure_rm.yml             # dynamic inventory (tag-scoped)
│   │   └── group_vars/              # all / os_linux / os_windows
│   └── playbooks/
│       ├── site-os-audit.yml        # guest-OS audit (audit_only)
│       ├── azure-controlplane-audit.yml  # control-plane engine
│       └── tasks/eval_control.yml   # per-control evaluator
├── scripts/                         # report + gate toolchain (stdlib + PyYAML)
│   ├── _common.py  validate_config.py  build_matrix.py  check_waivers.py
│   ├── merge_reports.py  goss_to_sarif.py  to_junit.py  render_html.py
│   ├── compliance_gate.py  notify_teams.py
├── config/
│   ├── benchmarks.yaml              # profile → role/version/audit-content
│   ├── cis-azure-controls.yaml      # data-driven control-plane controls
│   ├── thresholds.yaml              # per-environment gating posture
│   └── waivers.yaml                 # time-boxed, owned exceptions
├── .config/                         # yamllint / ansible-lint / ARC values
└── docs/                            # 01-10 deep-dive documentation
```

## Quick start

1. **Identity** — create one federated app/UAMI per environment (see
   [docs/02](docs/02-identity-and-access.md)) and store `AZURE_CLIENT_ID`,
   `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` as **Environment** secrets for
   `dev`, `test`, `prod`.
2. **Runners** — deploy the ephemeral ARC scale set into each VNet
   (`runner-scale-set.yml`, see [docs/03](docs/03-runner-topology.md)).
3. **Tag your fleet** — `cis_scan=true` + `cis_profile=<rhel9|ubuntu22|windows2022>`
   + `environment=<env>` on each VM.
4. **Run** — trigger **CIS Audit • On-demand** for `dev`, scope `control-plane`,
   `report_only=true`. Review the Security tab + job summary, then enable the
   nightly schedule.

Full onboarding: [docs/09-onboarding-guide.md](docs/09-onboarding-guide.md).

## Documentation index

| # | Doc | Contents |
| --- | --- | --- |
| 01 | [Architecture](docs/01-architecture.md) | End-to-end design, data flow, decisions |
| 02 | [Identity & access](docs/02-identity-and-access.md) | OIDC federation, least-privilege roles |
| 03 | [Runner topology](docs/03-runner-topology.md) | Reaching private VMs securely |
| 04 | [Ansible audit design](docs/04-ansible-audit-design.md) | audit_only, goss, control engine |
| 05 | [Reporting & evidence](docs/05-reporting-and-evidence.md) | Schema, SARIF, scoring, waivers |
| 06 | [Workflow reference](docs/06-workflows-reference.md) | Every input/output/permission |
| 07 | [Security & supply chain](docs/07-security-supply-chain.md) | Pinning, secrets, threat model |
| 08 | [Operations runbook](docs/08-operations-runbook.md) | Day-2, troubleshooting, DR |
| 09 | [Onboarding guide](docs/09-onboarding-guide.md) | Step-by-step rollout |
| 10 | [Engineer critique](docs/10-engineer-critique.md) | 1–10 self-assessment to 10/10 |
