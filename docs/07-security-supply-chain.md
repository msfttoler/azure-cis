# 07 — Security & Supply Chain

This is a security tool; it must hold itself to the standard it enforces.

## 1. Threat model (abridged)

| Threat | Mitigation |
| --- | --- |
| Stolen long-lived cloud credential | **None exist** — OIDC federation, short-lived tokens only |
| Over-privileged auditor mutates prod | Read-only roles + `audit_only`; deny-write Azure Policy on `id-cis-*` |
| Malicious fork PR exfiltrates secrets / abuses runners | Cloud jobs gated to same-repo PRs; self-hosted runners only on private repo; lint job is credential-free |
| Compromised third-party action (tag hijack) | **All actions SHA-pinned**; Dependabot-reviewed bumps |
| Compromised Galaxy role/collection | Exact version pins; audit content pinned to tagged tarballs |
| Secret leakage in logs | `AZURE_CORE_OUTPUT=none`; SSH key in `0600` file, scrubbed `always()` |
| Tampered evidence | `attest-build-provenance` signs `compliance.json` |
| Runner pivot into VNet | Ephemeral rootless pods, dedicated tainted node pool, network policy |
| Supply-chain on the runner itself | `step-security/harden-runner` egress monitoring/allow-listing |

## 2. Action pinning

Every `uses:` is pinned to a **full commit SHA**, with the human-readable
version in a trailing comment:

```yaml
# azure/login@v3.0.0
uses: azure/login@532459ea530d8321f2fb9bb10d1e0bcf23869a43
```

Pinned actions in this scaffold:

| Action | Version | SHA (prefix) |
| --- | --- | --- |
| actions/checkout | v6.0.3 | `df4cb1c0…` |
| azure/login | v3.0.0 | `532459ea…` |
| actions/setup-python | v6.2.0 | `a309ff8b…` |
| actions/cache | v5.0.5 | `27d5ce7f…` |
| actions/upload-artifact | v7.0.1 | `043fb46d…` |
| actions/download-artifact | v8.0.1 | `3e5f45b2…` |
| github/codeql-action (upload-sarif) | v3 | `dd903d2e…` |
| step-security/harden-runner | v2.19.4 | `9af89fc7…` |
| actions/github-script | v9.0.0 | `3a2844b7…` |
| actions/attest-build-provenance | v4.1.0 | `a2bbfa25…` |

`Dependabot` (`.github/dependabot.yml`, `github-actions` + `pip` ecosystems)
opens weekly PRs that update both the SHA and the comment; the PR gate validates
them before merge.

## 3. Dependency pinning

- **Python tooling** — `ansible/constraints.txt` pins `ansible-core`,
  `ansible-lint`, `yamllint`, etc. Enable `pip install --require-hashes` once a
  hash-locked file is generated for full integrity.
- **Galaxy collections** — `ansible/requirements.yml` pins every collection to an
  exact version.
- **Galaxy roles** — pinned to **immutable commit SHAs** (git tags are mutable),
  with the release in a trailing comment.
- **Audit content** — pinned to **commit-SHA tarball URLs** in
  `config/benchmarks.yaml` (`/archive/<sha>.tar.gz`), not branch heads.
- **ARC** — Helm charts pinned with `--version`; runner image pinned by tag
  (prefer digest in prod).
- **Azure SDK** — installed from the *pinned* azcollection’s own
  `requirements.txt`, so the collection version dictates a compatible matrix.

## 4. Read-only command allowlist (control plane)

Control definitions are data and may be edited in a PR, so the engine must not
let them become arbitrary shell **or arbitrary Azure calls**.
`_common.safe_az_command` (enforced in pre-flight via
`validate_config.py --controls`, which gates every cloud job) requires each
command to:

- start with `az` and **not** use `az rest`/`invoke` (which can issue any ARM verb);
- use a **read-only action verb** — `list` / `show` / `get` / `check` / `export`
  / `describe` (a positive allowlist, not a denylist);
- avoid secret-exposing verbs (`list-keys`, `show-connection-string`, …);
- contain no unquoted shell operators (`; | & < >`) or `` ` ``/`$(`/`${`
  substitution — while still allowing JMESPath `||`/`&&` inside the quoted
  `--query`; and
- contain no state-mutating verb (defence-in-depth denylist).

This is verified by unit cases (legit reads pass; `az rest --method POST`,
`list-keys`, pipes/chains/substitution/mutations all rejected).

## 5. Least-privilege GITHUB_TOKEN

`permissions: {}` at workflow scope; each job re-grants only what it needs (table
in [docs/06](06-workflows-reference.md)). Only the `report` job can write
security events / attestations / PR comments; only cloud jobs get `id-token`.

## 6. Runner hardening

- `step-security/harden-runner` on every hosted job — start in `audit`
  (egress observability), then move to `block` with an allowlist (Azure ARM,
  GitHub, PyPI, Galaxy, ghcr) once steady-state egress is known.
- Self-hosted pods: rootless, `runAsNonRoot`, `seccompProfile: RuntimeDefault`,
  resource limits, dedicated tainted node pool, ephemeral lifetime.

## 7. Secret handling

| Secret | Storage | Exposure window |
| --- | --- | --- |
| Azure identity ids | GitHub Environment secrets | n/a (identifiers, OIDC) |
| Audit SSH key | Azure Key Vault | fetched to `0600` file, scrubbed `always()` |
| GitHub App key (ARC) | Key Vault → AKS CSI mount | in-cluster only, never in logs |
| Teams webhook | Environment secret | passed via env to one step |

Nothing is written to the repo; `git` never sees a secret.

## 8. Safe-by-construction Ansible

- `audit_only=true` (set in `group_vars` **and** forced via `-e`) — no
  remediation task can run.
- Control-plane queries use only read verbs and **avoid JMESPath backtick
  literals**, so the bash `shell` task can never trigger command substitution
  from control data.
- `ansible.cfg`: `host_key_checking=True`, `StrictHostKeyChecking=accept-new`
  (accept new ephemeral hosts, reject *changed* keys = MITM protection).

## 9. Auditing the auditor

- Every run’s evidence bundle is attested and retained.
- The system’s own workflows are subject to the PR gate (it lints itself).
- SARIF history provides a tamper-evident timeline of posture.

## 10. Hardening backlog (path to even stronger posture)

1. Flip `harden-runner` to `egress-policy: block` with a curated allowlist.
2. Generate a hash-locked `constraints.txt` and enable `--require-hashes`.
3. Move guest-OS connectivity to **Azure Arc Run Command** to eliminate SSH keys.
4. Add `cosign`/artifact attestation verification as a release gate.
5. Enforce the deny-write Azure Policy on `id-cis-*` principals organization-wide.
