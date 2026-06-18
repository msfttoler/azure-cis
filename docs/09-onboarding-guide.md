# 09 — Onboarding Guide

A concrete, ordered rollout from zero to a green nightly audit. Estimated time:
half a day for the first environment.

## Phase 0 — Prerequisites

- [ ] An Azure subscription per environment (or one sub with clear RG separation).
- [ ] Permission to create app registrations / managed identities + role
      assignments in the target tenant.
- [ ] An AKS cluster (or capacity to create one) peered to each workload VNet for
      ARC runners — *only needed for the guest-OS plane*.
- [ ] This scaffold committed to a **private** GitHub repository.
- [ ] Code scanning enabled on the repo (Settings → Code security).

> **Tip:** stand up the **control plane** first (no runners/VNet needed), prove
> value, then add the guest-OS plane.

## Phase 1 — Identity (per environment)

Follow [docs/02](02-identity-and-access.md) §3. For `dev`:

```bash
az ad app create --display-name "id-cis-dev"
APP_ID=$(az ad app list --display-name id-cis-dev --query "[0].appId" -o tsv)
az ad sp create --id "$APP_ID"
az ad app federated-credential create --id "$APP_ID" --parameters '{
  "name":"gh-dev-env","issuer":"https://token.actions.githubusercontent.com",
  "subject":"repo:ORG/REPO:environment:dev","audiences":["api://AzureADTokenExchange"]}'
SUB=$(az account show --query id -o tsv)
az role assignment create --assignee "$APP_ID" --role Reader         --scope /subscriptions/$SUB
az role assignment create --assignee "$APP_ID" --role "Security Reader" --scope /subscriptions/$SUB
```

## Phase 2 — GitHub Environments

For each of `dev`, `test`, `prod` (Settings → Environments):

- [ ] Create the environment.
- [ ] Secrets: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`
      (+ optional `TEAMS_WEBHOOK`).
- [ ] `prod`: add **required reviewers** + restrict to the default branch.

## Phase 3 — First control-plane run (no runners needed)

1. Actions → **CIS Audit • On-demand**.
2. Inputs: `environment=dev`, `audit_scope=control-plane`, `report_only=true`.
3. Run. Expected: `discover` + `control_plane_audit` + `report` succeed;
   `guest_os_audit` is skipped (no in-scope hosts yet).
4. Review **Security tab** (category `cis-dev`) + the run **Summary**.

If you see many `errored` control-plane findings → the identity is missing read
RBAC (Phase 1). Fix and re-run.

## Phase 4 — Tag your VM fleet

On every VM you want audited:

| Tag | Example | Meaning |
| --- | --- | --- |
| `cis_scan` | `true` | Opt the VM into scanning |
| `cis_profile` | `rhel9` / `ubuntu22` | Selects the benchmark role (Windows is a disabled extension — see docs/04 §5) |
| `environment` | `dev` | Grouping/metadata |

```bash
az resource tag --ids <vm-id> --tags cis_scan=true cis_profile=rhel9 environment=dev
```

Verify discovery:
```bash
az login   # as the audit identity / your account
ansible-inventory -i ansible/inventories/azure_rm.yml --graph
```

## Phase 5 — Deploy ARC runners (guest-OS plane)

1. Ensure AKS exists (`rg-cis-<env>` / `aks-cis-<env>`) peered to the workload
   VNet, with a tainted node pool `agentpool=cisaudit`.
2. Store the ARC GitHub App private key as a secret in `kv-cis-<env>`. The
   `runner-scale-set.yml` workflow pulls it from Key Vault into a `0600` temp
   file, creates a Kubernetes Secret (`cis-arc-gh-app`) from it, and `shred`s the
   file — the key is never passed via `helm --set`.
3. Set repo **variables** `RUNNER_GITHUB_CONFIG_URL`, `RUNNER_GH_APP_ID`,
   `RUNNER_GH_APP_INSTALLATION_ID`, `RUNNER_GH_APP_KEY_VAULT`,
   `RUNNER_GH_APP_KEY_SECRET`.
4. Actions → **Ops • Runner Scale Set** → `environment=dev`, `action=upgrade`.
5. Confirm runners register with labels `self-hosted, cis-audit, dev`.

## Phase 6 — Audit SSH key (Linux guest-OS)

1. Create a dedicated low-privilege audit user (`aziaudit`) on the VMs (or via
   image/cloud-init) with sudo read access for CIS checks.
2. Store its **private** key as secret `cis-audit-ssh-key` in `kv-cis-<env>`.
3. NSG: allow 22 from the **runner subnet only**.

> Prefer the **Azure Arc Run Command** path ([docs/03](03-runner-topology.md) §3C)
> to skip SSH key management entirely.

## Phase 7 — First full run

Actions → **CIS Audit • On-demand** → `environment=dev`, `audit_scope=all`,
`benchmark_level=level1-server`, `report_only=true`. Expect a per-profile
`guest_os_audit` leg plus the control plane, merged into one report.

## Phase 8 — Enable enforcement + schedule

1. Tune `config/thresholds.yaml` to your reality (start lenient, ratchet up).
2. Move `test`/`prod` matrix entries to `report_only: false` (already the default
   in `cis-audit-scheduled.yml`).
3. The nightly schedule is already active — confirm the first 06:00 UTC run.
4. (Optional) Add `TEAMS_WEBHOOK` for regression alerts.

## Phase 9 — Steady state

- Triage via [docs/08](08-operations-runbook.md).
- Let **Dependabot** PRs keep actions/deps current (PR gate validates).
- Ratchet `min_score` upward and `fail_on` downward as posture improves.
- Periodically review/renew waivers (pre-flight warns ≤14 days before expiry).

## Rollout checklist (per environment)

- [ ] Federated identity + least-privilege roles
- [ ] GitHub Environment + secrets (+ reviewers for prod)
- [ ] Control-plane run green
- [ ] VMs tagged + discovered
- [ ] ARC runners registered
- [ ] Audit SSH key (or Arc) wired
- [ ] Full run green in `report_only`
- [ ] Thresholds tuned; enforcement enabled
- [ ] Nightly schedule confirmed
