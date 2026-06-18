# 01 — Architecture

## 1. Purpose & scope

This system continuously answers one question for auditors and engineers alike:

> *“Is our Azure estate — both the cloud resources and the operating systems
> running on our VMs — compliant with the CIS Benchmarks right now, and can we
> prove it?”*

It is an **assessment** system, not a remediation system. It is designed to be
safe to run against production at any time because it never mutates state.

## 2. The two compliance planes

CIS compliance for an Azure workload lives in two distinct places, and a credible
program must cover both:

```
                       ┌─────────────────────────────────────────────┐
                       │            Your Azure subscription            │
                       │                                               │
  CONTROL PLANE  ──►   │  Storage · NSGs · Key Vault · SQL · Disks ·   │
  (CIS Azure           │  Defender · Monitor · RBAC · ...              │
   Foundations)        │                                               │
                       │   ┌───────────────┐   ┌───────────────┐       │
  GUEST-OS PLANE ──►   │   │  VM (RHEL 9)  │   │ VM (Ubuntu 22)│  ...  │
  (CIS OS              │   │  sshd, auditd │   │ pam, sysctl   │       │
   benchmarks)         │   └───────────────┘   └───────────────┘       │
                       └─────────────────────────────────────────────┘
```

| | Control plane | Guest OS |
| --- | --- | --- |
| **Benchmark** | CIS Microsoft Azure Foundations | CIS RHEL 9 / Ubuntu 22.04 (Windows = extension) |
| **What** | ARM resource configuration | In-OS settings (files, services, kernel) |
| **Existing Ansible** | `azure.azcollection` queries | `ansible-lockdown` roles |
| **Network need** | ARM API (public) | VM private network |
| **Runner** | GitHub-hosted | Ephemeral self-hosted in VNet |

Treating these as separate but unified planes is the central architectural
decision. They share one report schema, one gate, and one evidence bundle, but
they run in different trust/network zones.

## 3. End-to-end data flow

```
 trigger (schedule | dispatch | PR)
        │
        ▼
 ┌──────────────┐   lint, validate config, expire stale waivers
 │  preflight   │   (GitHub-hosted, no cloud creds)
 └──────┬───────┘
        ▼
 ┌──────────────┐   az login (OIDC) → ansible-inventory (azure_rm)
 │   discover   │   → build_matrix.py → {profiles[], host_count}
 └──────┬───────┘   ↳ inventory.json artifact (evidence)
        │
        ├───────────────────────────┬──────────────────────────────┐
        ▼                           ▼                              │
 ┌──────────────────┐      ┌─────────────────────┐                 │
 │ control_plane_   │      │  guest_os_audit      │  matrix:        │
 │ audit (hosted)   │      │  (self-hosted, VNet) │  rhel9/ubuntu22/│
 │                  │      │                      │  windows2022    │
 │ az queries →     │      │ ansible-lockdown     │                 │
 │ controlplane-    │      │ audit_only=true →    │                 │
 │ results.json     │      │ goss JSON per host   │                 │
 └────────┬─────────┘      └──────────┬───────────┘                 │
          │  results-control-plane     │  results-guest-<profile>    │
          └──────────────┬─────────────┘                            │
                         ▼                                          │
                 ┌───────────────┐                                 │
                 │    report     │  merge_reports → compliance.json │
                 │  (hosted)     │  → SARIF / JUnit / HTML          │
                 │               │  → compliance_gate → enforce     │
                 └───────┬───────┘                                 │
        ┌────────────────┼─────────────────┬───────────────┐       │
        ▼                ▼                 ▼               ▼       │
   Security tab     Evidence artifact   PR comment     Teams alert │
   (SARIF)          (attested JSON)     job summary    (on regress)│
```

## 4. Why GitHub Actions (vs. Azure DevOps / Tower / cron)

- **OIDC-native.** Actions issues short-lived OIDC tokens that Entra trusts via
  workload-identity federation — no service-principal secrets to rotate.
- **Security tab integration.** SARIF upload turns compliance findings into
  first-class, de-duplicated, trackable alerts with history.
- **Reusable workflows + environments.** One audited engine, many callers, with
  environment approval gates and scoped secrets.
- **Ephemeral runners (ARC).** Scale-to-zero runners inside the VNet give private
  VM reachability without a standing bastion fleet.

## 5. Key design decisions (and their trade-offs)

| Decision | Why | Trade-off / mitigation |
| --- | --- | --- |
| `audit_only=true` everywhere | Safe against prod; separation of audit vs. fix | No auto-fix — remediation is a separate, gated pipeline (see docs/08) |
| Two planes, one schema | Unified score, single source of truth | Slightly more glue (`merge_reports.py`) — covered by tests |
| Data-driven control plane (offenders-list contract) | New control = data-only PR; explainable | Hand-curated controls vs. a 3rd-party scanner — extensible by design |
| Self-hosted runners only for guest-OS | Private VM reachability + least exposure | Runner ops cost — mitigated by ARC scale-to-zero |
| SHA-pinned everything | Supply-chain integrity | Bumps need PRs — automated via Dependabot |
| Per-environment identity + gate | Blast-radius isolation; prod ≠ dev | More setup — scripted in onboarding |

## 6. What “compliant” means here (scoring)

`score = passed / (passed + failed) × 100`, where **waived** findings (accepted,
time-boxed risk) and **errored** findings (inconclusive — e.g., a permissions gap
on a query) are excluded from the denominator. The gate then layers severity and
must-pass-control rules on top of the raw score. See
[docs/05](05-reporting-and-evidence.md) for the full model.

## 7. Non-goals

- **Not** a remediation engine (by design — see docs/08 for the companion pattern).
- **Not** a replacement for Azure Policy / Defender for Cloud — it complements
  them, using *your* Ansible content as the source of truth and producing
  developer-facing, PR-native evidence.
- **Not** a secrets store — all identity is federated/OIDC.
