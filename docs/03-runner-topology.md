# 03 — Runner Topology

The single hardest networking problem in this system is: **GitHub-hosted runners
cannot reach private Azure VMs.** The guest-OS audit must run from *inside* (or
peered to) the workload VNet. This document covers the options, the recommended
design, and the security controls.

## 1. Which jobs need VNet access?

| Job | Network requirement | Runner |
| --- | --- | --- |
| preflight | none | GitHub-hosted |
| discover | ARM API (public) | GitHub-hosted |
| control_plane_audit | ARM API (public) | GitHub-hosted |
| **guest_os_audit** | **SSH/WinRM to private VM IPs** | **self-hosted, in VNet** |
| report | none | GitHub-hosted |

Only `guest_os_audit` needs in-VNet runners; everything else stays on
GitHub-hosted runners for simplicity and patching.

## 2. Recommended: ARC ephemeral runner scale set on AKS

[Actions Runner Controller (ARC)](https://docs.github.com/actions/hosting-your-own-runners/managing-self-hosted-runners-with-actions-runner-controller)
runs runner *pods* on AKS. Each job gets a fresh pod that is destroyed
afterward — **scale-to-zero** between nightly audits, no standing fleet.

```
            GitHub (ARC listener, OIDC to GitHub App)
                          │  (controller watches for jobs labeled cis-audit)
                          ▼
   ┌───────────────────────────────────────────────────────────┐
   │  AKS cluster (private)        VNet: vnet-cis-prod           │
   │  node pool: cisaudit (tainted)                              │
   │     ┌──────────────┐   ephemeral, rootless                  │
   │     │ runner pod    │──SSH(22)──►  VM (RHEL9, 10.0.x.x)      │
   │     └──────────────┘──WinRM(5986)► VM (Win2022, 10.0.y.y)    │
   │            ▲ kubelet identity = UAMI (Key Vault CSI)         │
   └────────────┼──────────────────────────────────────────────┘
                │ peered / same VNet as the workload subnets
```

`runner-scale-set.yml` provisions this via Helm; tuning lives in
`.config/arc-values.yaml` (rootless, `runAsNonRoot`, dedicated node pool,
resource limits, `minRunners: 0`).

### Why ARC over a static VM runner

| | ARC scale set | Static self-hosted VM |
| --- | --- | --- |
| Lifetime | Per-job ephemeral | Long-lived (drift, patching) |
| Idle cost | Zero (scale to 0) | Always-on |
| Blast radius | Pod, destroyed after | Persistent host |
| Job isolation | Fresh pod each run | Shared workspace risk |

## 3. Reaching the VMs: three connection patterns

### A. SSH/WinRM over private networking (default in this scaffold)
The runner connects to the VM’s **private IP** (the `azure_rm` inventory sets
`ansible_host` to the private address). The audit SSH key is fetched from Key
Vault at run time and scrubbed afterward. NSGs allow 22/5986 **only** from the
runner subnet — never the Internet (which the control-plane audit itself flags!).

### B. Azure Bastion tunneling
Where direct SSH is disallowed, tunnel through Bastion
(`az network bastion tunnel`) and point Ansible at the local tunnel endpoint via
`ansible_ssh_common_args`. No inbound ports on the VM at all.

### C. Azure Arc + Run Command (no SSH at all)
For VMs (or non-Azure servers) onboarded to **Azure Arc**, replace the SSH
transport with `az connectedmachine run-command` / `az ssh arc`. This removes key
management entirely — auth is the federated identity + Arc. Recommended end-state
for high-security estates. (Swap the connection in `group_vars/os_linux.yml` and
the key-materialization step accordingly.)

## 4. Self-hosted runner security (non-negotiable)

GitHub explicitly warns against self-hosted runners on **public** repos because
fork PRs could execute on them. Controls applied here:

1. **Private repository** (or the PR gate never schedules guest-OS work — it only
   does control-plane on hosted runners, and only for same-repo PRs).
2. **Ephemeral pods** — no state survives a job.
3. **Rootless, `runAsNonRoot`, seccomp RuntimeDefault** (`arc-values.yaml`).
4. **Dedicated, tainted node pool** (`agentpool=cisaudit`) — audit runners never
   co-schedule with workloads.
5. **Egress control** — `step-security/harden-runner` (audit→block once the
   allowlist is known) on the hosted jobs; AKS network policy on the pods.
6. **Least-privilege kubelet identity** — Key Vault access via CSI driver scoped
   to the audit vault only.

## 5. Labels & matrix wiring

The reusable workflow’s guest-OS job uses
`runs-on: ${{ fromJSON(inputs.runner_labels) }}`. Callers pass, e.g.,
`'["self-hosted","cis-audit","prod"]'`. The ARC scale set is named
`cis-audit-<env>` and registered with matching labels, so prod jobs land only on
prod-VNet runners.

## 6. Capacity & concurrency

- `max-parallel: 4` per OS-profile matrix leg, `maxRunners: 10` per scale set →
  bounded fan-out that respects API/SSH limits.
- `concurrency` on the reusable workflow prevents two audits racing the same
  environment.
- `timeout-minutes: 120` on the guest-OS job caps a stuck host.

## 7. Cost note

With `minRunners: 0`, the only standing cost is the AKS control plane + a small
system node pool. The `cisaudit` node pool can use the **cluster autoscaler**
(min 0) or **spot** nodes — audits are interruptible and simply re-run.
