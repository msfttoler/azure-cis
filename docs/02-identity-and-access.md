# 02 — Identity & Access

This system uses **keyless authentication** end to end. There are no Azure
client secrets or certificates stored in GitHub. Instead, GitHub Actions
presents a short-lived **OIDC token** that Microsoft Entra ID trusts via a
**federated identity credential**.

## 1. Identity model

One **federated identity per environment** (`dev`, `test`, `prod`), each bound to
a GitHub **Environment** of the same name. This gives blast-radius isolation: a
compromised or misconfigured `dev` run can never touch `prod`.

```
GitHub Environment: prod ──(OIDC token, sub=...:environment:prod)──►  Entra app/UAMI: id-cis-prod
                                                                       │  federated credential
                                                                       ▼
                                                            Azure RBAC: Reader (+ data-plane reader)
                                                            scoped to subscription "sub-prod"
```

You may use either:

- a **User-Assigned Managed Identity (UAMI)** with a federated credential, or
- an **App Registration (service principal)** with a federated credential.

UAMI is preferred when the control node also runs in Azure; app registration is
simplest for pure GitHub-hosted use. Both are secretless.

## 2. Least-privilege roles

Auditing is **read-only**, so the identity needs only read roles. Grant the
*minimum* that lets the queries and the OS connection work:

| Capability | Role | Scope |
| --- | --- | --- |
| Enumerate + read resource config | **Reader** | subscription |
| Read NSG effective rules, Key Vault properties | Reader (covers control-plane queries) | subscription |
| Defender for Cloud pricing read | **Security Reader** | subscription |
| Read the audit SSH key from Key Vault | **Key Vault Secrets User** | the `kv-cis-<env>` vault only |
| (Optional) Run-Command on Arc/VM instead of SSH | **Virtual Machine User Login** / Arc equivalent | resource group |

> The identity must **not** have Contributor or any write role. The whole point
> of `audit_only` is defeated if the auditor can change things. Enforce this with
> an Azure Policy that denies write role assignments to the `id-cis-*` principals.

## 3. Federated credential subject

Scope the federation **as tightly as the trigger model allows**. For
environment-bound jobs, federate on the environment subject:

```
issuer:   https://token.actions.githubusercontent.com
subject:  repo:<org>/<repo>:environment:prod
audience: api://AzureADTokenExchange
```

Because the reusable workflow’s cloud jobs all declare `environment: <env>`, the
`environment:` subject is the correct, narrowest claim. Avoid the broad
`repo:<org>/<repo>:ref:refs/heads/*` subject for prod.

### CLI to create it (app registration example)

```bash
az ad app create --display-name "id-cis-prod"
APP_ID=$(az ad app list --display-name id-cis-prod --query "[0].appId" -o tsv)
az ad sp create --id "$APP_ID"

az ad app federated-credential create --id "$APP_ID" --parameters '{
  "name": "gh-prod-env",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:ORG/REPO:environment:prod",
  "audiences": ["api://AzureADTokenExchange"]
}'

# Least-privilege assignments (subscription = sub-prod)
SUB=$(az account show --query id -o tsv)
az role assignment create --assignee "$APP_ID" --role "Reader"          --scope "/subscriptions/$SUB"
az role assignment create --assignee "$APP_ID" --role "Security Reader"  --scope "/subscriptions/$SUB"
az role assignment create --assignee "$APP_ID" --role "Key Vault Secrets User" \
  --scope "/subscriptions/$SUB/resourceGroups/rg-cis-prod/providers/Microsoft.KeyVault/vaults/kv-cis-prod"
```

## 4. GitHub configuration

For **each** environment (`Settings → Environments → <env>`):

1. **Environment secrets** (identifiers; stored as secrets so they can differ per env):
   - `AZURE_CLIENT_ID` — the app/UAMI client id
   - `AZURE_TENANT_ID` — the Entra tenant id
   - `AZURE_SUBSCRIPTION_ID` — the target subscription id
   - `TEAMS_WEBHOOK` *(optional)* — incoming webhook for regression alerts
2. **Required reviewers** on `prod` (and optionally `test`) so a human approves
   before any cloud login occurs.
3. **Deployment branch rule**: restrict `prod` to the default branch.

Callers pass `secrets: inherit`; because the reusable workflow’s jobs declare
`environment: <env>`, the correct environment-scoped secrets resolve at run time.

## 5. Why `permissions:` is empty at the top

The reusable workflow sets `permissions: {}` globally and re-grants the minimum
per job:

| Job | `id-token` | `contents` | `security-events` | `attestations` | `pull-requests` |
| --- | :--: | :--: | :--: | :--: | :--: |
| preflight | – | read | – | – | – |
| discover | write | read | – | – | – |
| control_plane_audit | write | read | – | – | – |
| guest_os_audit | write | read | – | – | – |
| report | write | read | **write** | **write** | **write** |

`id-token: write` is what lets the job mint the OIDC token; nothing else gets it.

## 6. Token hygiene

- `AZURE_CORE_OUTPUT=none` keeps `az` output out of logs.
- The audit SSH key is pulled from Key Vault into a `0600` file and **scrubbed in
  an `always()` step** so it never lingers on the runner.
- OIDC access tokens are short-lived (≈1 hour for SP-based login); jobs are
  time-boxed (`timeout-minutes`) well within that.

## 7. Fork-safety

Cloud-touching work is gated so untrusted forks can never assume the identity:
the PR gate runs the live posture job only when
`github.event.pull_request.head.repo.full_name == github.repository`. Forks still
get full linting (no credentials required).
