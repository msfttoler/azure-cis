# 04 — Ansible Audit Design

This system deliberately reuses **existing** Ansible content rather than
reinventing CIS logic. Two engines, both read-only.

## 1. Guest-OS plane — ansible-lockdown in `audit_only` mode

[ansible-lockdown](https://github.com/ansible-lockdown) publishes maintained CIS
benchmark roles (RHEL9-CIS, UBUNTU22-CIS, Windows-2022-CIS, …). They are
primarily *remediation* roles, but every modern role ships an **audit path**
powered by [goss](https://github.com/goss-org/goss).

> **Default profiles:** RHEL 9 and Ubuntu 22.04 are wired in and validated.
> **Windows is a disabled extension** — see §5 — because a public
> `Windows-2022-CIS-Audit` goss content repo does not exist and Windows
> credential provisioning differs from Linux.

### The audit variables (verified against RHEL9-CIS defaults)

| Variable | Value here | Effect |
| --- | --- | --- |
| `audit_only` | `true` | **Run the audit, skip ALL remediation tasks.** This is the safety guarantee. |
| `run_audit` | `true` | Execute the goss audit. |
| `setup_audit` | `true` | Install the goss binary + fetch audit content. |
| `fetch_audit_output` | `true` | Pull each host’s goss JSON back to the controller. |
| `get_audit_binary_method` | `download` | How goss arrives on the host. |
| `audit_content` | `get_url` | Pull pinned audit content tarball. |
| `audit_conf_source` | pinned tarball URL | **Version-pins** the goss checks (per profile). |
| `skip_reboot` | `true` | Never reboot during an audit. |

These are set defensively in `group_vars/all.yml` *and* re-asserted via `-e` on
the command line by the workflow (CLI `-e` is highest precedence), so the audit
is read-only even if someone hand-runs the playbook.

### How a guest-OS run executes

```
ansible-playbook ansible/playbooks/site-os-audit.yml \
  -i ansible/inventories/azure_rm.yml \
  --limit cis_profile_rhel9 \
  -e audit_only=true -e run_audit=true -e setup_audit=true \
  -e fetch_audit_output=true -e fetch_audit_output_destination=$GITHUB_WORKSPACE/out \
  --tags level1-server,audit
```

1. The play `hosts: cis_profile_rhel9` binds the **RHEL9-CIS** role to the
   RHEL 9 hosts discovered by the dynamic inventory.
2. `pre_tasks` (tagged `always`, so they survive `--tags` filtering) load
   `config/benchmarks.yaml` and pin `audit_conf_source` + `benchmark_version`
   for that profile.
3. The role installs goss, fetches the pinned audit content, runs the checks,
   and — because `fetch_audit_output=true` — copies the per-host goss **JSON**
   into the workflow workspace.
4. `merge_reports.py` ingests that JSON downstream.

### CIS levels via tags

ansible-lockdown uses tags `level1-server`, `level2-server`,
`level1-workstation`, `level2-workstation`. The workflow’s `benchmark_level`
input maps straight to these, so `prod` can demand `level2-server` while `dev`
runs `level1-server`.

### Pinning audit content

`audit_conf_source` points at a **tagged tarball** of the matching `*-CIS-Audit`
repo (e.g. `RHEL9-CIS-Audit/archive/refs/heads/benchmark-v2.0.0.tar.gz`). A
benchmark revision is therefore an explicit, reviewable edit to
`config/benchmarks.yaml`, never a silent upstream change.

> **Why goss?** It checks not just that config files say the right thing, but
> that the **running** state matches — reducing the false-positives endemic to
> file-only scanners.

## 2. Control plane — data-driven `azure.azcollection` / `az`

The CIS Microsoft Azure Foundations Benchmark is about *resource* configuration,
so there is no in-VM agent. We evaluate it from a hosted runner using a tiny,
auditable engine.

### The “offenders list” contract

Every control in `config/cis-azure-controls.yaml` declares a `command` that
prints a **JSON array of non-compliant resources**. A control **passes iff that
array is empty.** That is the entire contract.

```yaml
- id: CIS-Azure-3.1
  title: "Ensure 'Secure transfer required' is enabled on Storage Accounts"
  severity: high
  command: >-
    az storage account list --query "[?!enableHttpsTrafficOnly].{name:name,resourceGroup:resourceGroup}" -o json
  remediation: "az storage account update -n <name> -g <rg> --https-only true"
```

`tasks/eval_control.yml` runs the command, parses stdout, and records a uniform
result. Adding a control is a **pure-data PR** that flows through the PR gate —
no engine changes, every result explainable.

### Why this design

| Property | How |
| --- | --- |
| **Safe** | Only `list` / `*_info` style reads; no mutation verbs. |
| **Shell-injection-proof** | A strict allowlist (`_common.safe_az_command`, enforced in pre-flight via `validate_config.py --controls`) requires every command to start with `az`, **requires a read-only action verb** (`list`/`show`/`get`/`check`/`export`/`describe`), rejects `az rest`/`invoke` and secret-exposing verbs (`list-keys`, …), forbids unquoted shell operators and `` ` ``/`$(`/`${` substitution, and bans state-mutating verbs. Queries also avoid JMESPath backtick literals (use `!field`). PR-edited control data therefore cannot become arbitrary shell *or* arbitrary Azure calls. |
| **Explainable** | Each failure carries the offending resource names + remediation. |
| **Extensible** | New control = new list entry. |
| **Resilient** | A failing/denied query is recorded as `errored` (inconclusive), not silently passed. |

### Output

The playbook writes `controlplane-results.json`:

```json
{
  "plane": "control-plane",
  "benchmark_version": "v3.0.0",
  "subscription_id": "…", "subscription_name": "…",
  "results": [
    {"id":"CIS-Azure-3.1","passed":true,"offender_count":0,"offenders":[], …},
    {"id":"CIS-Azure-6.1","passed":false,"offender_count":1,
     "offenders":[{"name":"nsg-web","resourceGroup":"rg-net"}], "severity":"critical", …}
  ]
}
```

## 3. Dynamic inventory & scoping

`inventories/azure_rm.yml` (the `azure.azcollection` plugin):

- **Opt-in only:** `exclude_host_filters` drops any VM not tagged `cis_scan=true`.
- **Profile grouping:** `keyed_groups` builds `cis_profile_<value>` from the
  `cis_profile` tag, which both selects the role and feeds the matrix.
- **Private addressing:** `hostvar_expressions` sets `ansible_host` to the private
  IP so in-VNet runners connect correctly.

`scripts/build_matrix.py` reads the inventory snapshot and emits only the
profiles that (a) have hosts and (b) are known in `benchmarks.yaml`, so empty
profiles never spawn idle matrix legs and the guest-OS job is skipped entirely
when nothing is in scope.

## 4. Idempotency & connection model

- Auditing is naturally idempotent (read-only), so re-runs are free and safe.
- Linux: SSH + `become: true` (many CIS checks read root-owned files) — still
  read-only because `audit_only=true`.
- Windows: WinRM/HTTPS (or OpenSSH) with cert validation.
- `ansible.cfg` enables fact caching, `accept-new` host-key policy (ephemeral
  cloud hosts) while still rejecting *changed* keys, and pipelining for speed.

## 5. Extending to more OSes

Add a profile to `benchmarks.yaml`, a matching `roles:` entry in
`requirements.yml` (e.g. `RHEL8-CIS`, `AMAZON2023-CIS`), and a play in
`site-os-audit.yml`. Tag the VMs `cis_profile=<new>`. No workflow changes needed —
`build_matrix.py` discovers it automatically.

### Re-enabling Windows (the disabled extension)

Windows Server 2022 ships *commented out* across `benchmarks.yaml`,
`requirements.yml` and `site-os-audit.yml`. To enable it you must supply the two
things the public project doesn’t give you:

1. **Audit content** — a goss content source for the Windows benchmark (there is
   no public `Windows-2022-CIS-Audit`). Point `audit_conf_source` at your pinned
   tarball.
2. **Connectivity** — use OpenSSH on Windows Server 2022 (reuse the Key Vault SSH
   key, as templated in `group_vars/os_windows.yml`) or fetch WinRM credentials
   from Key Vault in a secured step.

Then uncomment the three Windows blocks and tag hosts `cis_profile=windows2022`.
