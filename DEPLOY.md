# Deploy to Azure with GitHub Actions

This guide walks you through deploying the CIS Compliance Audit System to Azure as an end-to-end demo using GitHub Actions.

## Table of Contents

1. [Quick Start (5 minutes)](#quick-start)
2. [Manual Setup (step-by-step)](#manual-setup)
3. [Understanding the Architecture](#architecture)
4. [Running the E2E Demo](#running-the-demo)
5. [Troubleshooting](#troubleshooting)

---

## Quick Start

The fastest way to get up and running:

```bash
# 1. Clone and enter the repository
git clone https://github.com/msfttoler/azure-cis.git
cd azure-cis

# 2. Make setup scripts executable
chmod +x scripts/setup/*.sh

# 3. Run the quick-deploy script
./scripts/setup/quick-deploy.sh \
  --repo "msfttoler/azure-cis" \
  --environment "demo" \
  --location "eastus"
```

That's it! The script will:
- ✅ Create an Entra ID app with GitHub OIDC federation
- ✅ Configure GitHub Secrets for the environment
- ✅ Deploy infrastructure to Azure
- ✅ Trigger the E2E audit workflow
- ✅ Provide links to view results

**Then:**
1. Watch the workflow run: https://github.com/msfttoler/azure-cis
2. Review the Security tab for SARIF results
3. Download the HTML report from artifacts

---

## Manual Setup

If you prefer step-by-step control, follow this process:

### Prerequisites

- ✅ Azure CLI (`az`) - [install](https://docs.microsoft.com/cli/azure/install-azure-cli)
- ✅ GitHub CLI (`gh`) - [install](https://cli.github.com)
- ✅ SSH key pair (for VM access) - `ssh-keygen -t ed25519`
- ✅ GitHub repository with Actions enabled

### Step 1: Authenticate

```bash
# Login to Azure
az login

# Authenticate with GitHub
gh auth login
```

### Step 2: Create Federated Identity

Create an Entra ID app with GitHub OIDC federation (keyless auth):

```bash
./scripts/setup/create-oidc-federated-app.sh \
  --app-name "cis-audit-demo" \
  --github-repo "msfttoler/azure-cis" \
  --environment "demo"
```

This will output:
```
AZURE_CLIENT_ID:       12345678-1234-1234-1234-123456789012
AZURE_TENANT_ID:       87654321-4321-4321-4321-210987654321
AZURE_SUBSCRIPTION_ID: abcdef01-2345-6789-abcd-ef0123456789
```

**Copy these values** — you'll need them next.

### Step 3: Configure GitHub Secrets

Add the credentials to your GitHub environment:

```bash
./scripts/setup/setup-github-secrets.sh \
  --repo "msfttoler/azure-cis" \
  --environment "demo" \
  --client-id "12345678-1234-1234-1234-123456789012" \
  --tenant-id "87654321-4321-4321-4321-210987654321" \
  --subscription-id "abcdef01-2345-6789-abcd-ef0123456789"
```

Or manually via GitHub:

1. Go to: https://github.com/msfttoler/azure-cis/settings/secrets/actions
2. Add three **repository** secrets:
   - `AZURE_CLIENT_ID`
   - `AZURE_TENANT_ID`
   - `AZURE_SUBSCRIPTION_ID`

> **Why repository secrets, not environment secrets?** The audit runs through a
> reusable workflow called with `secrets: inherit`. A reusable-workflow-calling
> job can't declare an `environment`, so it can only inherit repo/org-level
> secrets — environment-scoped secrets fail with *"Secret AZURE_CLIENT_ID is
> required, but not provided while calling."* The `demo` environment is still
> created (it sets the OIDC token subject `repo:…:environment:demo`).

Optional: Also add `SSH_PUBLIC_KEY` (your public SSH key) for VM access.

### Step 4: Deploy Infrastructure

**Option A: Via GitHub UI**

1. Go to: https://github.com/msfttoler/azure-cis
2. Select **"Deploy Infrastructure"** workflow
3. Click **"Run workflow"**
4. Fill in:
   - Environment: `demo`
   - Location: `eastus`
   - Deploy demo VMs: ✅
5. Click **"Run workflow"**

**Option B: Via CLI**

```bash
gh workflow run 01-deploy-infrastructure.yml \
  -R msfttoler/azure-cis \
  -f environment="demo" \
  -f location="eastus" \
  -f deploy_demo_vms=true
```

**Wait for completion** (~5–10 minutes). The workflow will:
- ✅ Create a Resource Group
- ✅ Deploy Storage Account (for evidence)
- ✅ Deploy Key Vault (for secrets)
- ✅ Deploy Virtual Network
- ✅ Deploy 2 demo VMs (1 Linux, 1 Windows)
- ✅ Deploy monitoring/logging

### Step 5: Run the E2E Audit

Once infrastructure is ready:

1. Go to: https://github.com/msfttoler/azure-cis
2. Select **"CIS Audit • End-to-End Demo"** workflow
3. Click **"Run workflow"**
4. Configure:
   - Environment: `demo` (default)
   - Location: `eastus` (used only when deploying infra)
   - Deploy infra: ✅ (or ❌ if already deployed)
   - Include guest OS: ❌ (off by default; enable to audit guest OS — **requires** ephemeral self-hosted runners inside the VNet)
   - Min score: `70`
   - Report only: ✅ (observability mode — publishes findings but does not fail the run)
   - Cleanup after: ❌
5. Click **"Run workflow"**

**This will:**
- Audit the Azure control plane (ARM API: Storage, NSGs, Key Vault, etc.) on a GitHub-hosted runner
- If **Include guest OS** is enabled: discover demo VMs and run guest-OS scans (requires ephemeral self-hosted runners)
- Merge results and generate SARIF, HTML, JSON, and JUnit reports
- Upload a single artifact: `cis-evidence-<environment>`
- Auto-post SARIF to **Security ▸ Code scanning**
- Gate on `min_score` only when `report_only` is `false`

---

## Architecture

### Deployment Topology

```
GitHub Actions Workflow
├─ (1) Deploy Infrastructure
│  ├─ Resource Group
│  ├─ Storage Account (evidence)
│  ├─ Key Vault (secrets)
│  ├─ Virtual Network
│  └─ Demo VMs (Linux + Windows)
│
├─ (2) Discover Resources
│  └─ Query: Find tagged VMs
│
├─ (3) Control Plane Audit
│  └─ ARM API queries
│     ├─ Storage Account settings
│     ├─ NSG rules
│     ├─ Key Vault properties
│     └─ ...other control plane checks
│
├─ (4) Guest OS Audit (per VM profile)
│  └─ SSH into each VM
│     ├─ ansible-lockdown RHEL 9 role
│     ├─ ansible-lockdown Ubuntu 22 role
│     └─ ansible-lockdown Windows 2022 role
│
├─ (5) Merge Reports
│  └─ Normalize all results into compliance.json
│
└─ (6) Gate & Report
   ├─ Check score vs threshold
   ├─ Generate SARIF for Security tab
   ├─ Generate HTML report
   └─ Generate JUnit for CI systems
```

### Authentication Flow

```
GitHub Action
   │
   ├─ Request OIDC token (GitHub OIDC Provider)
   │
   ├─ Token contains:
   │  ├─ issuer: https://token.actions.githubusercontent.com
   │  ├─ subject: repo:msfttoler/azure-cis:environment:demo
   │  └─ audience: api://AzureADTokenExchange
   │
   └─ Exchange for Azure Access Token (Microsoft Entra ID)
      │
      └─ Entra checks federated credential:
         ├─ Issuer matches ✅
         ├─ Subject matches ✅
         └─ Grant access ✅
            │
            └─ Action runs as Managed Identity with Reader + Security Reader roles
```

**No secrets needed!** All authentication is keyless.

---

## Running the Demo

### View Results in Real-Time

```bash
# Watch the workflow
gh run list -R msfttoler/azure-cis --workflow 02-demo-end-to-end.yml

# Stream job logs
gh run view <run-id> --log -R msfttoler/azure-cis

# Download artifacts
gh run download <run-id> -R msfttoler/azure-cis -D ./results/
```

### Check Results After Completion

1. **Security Tab (SARIF):**
   - https://github.com/msfttoler/azure-cis/security/code-scanning

2. **Artifacts:**
   - Single artifact: `cis-evidence-<environment>` (e.g. `cis-evidence-demo`) containing:
     - `index.html` — HTML compliance dashboard
     - `compliance.json` — normalized JSON evidence bundle
     - `compliance.sarif` — SARIF (also auto-uploaded to Security ▸ Code scanning)
     - `compliance.junit.xml` — JUnit results

3. **Job Summary:**
   - Click on the workflow run → review the job summary for quick metrics

### Example: View HTML Report Locally

```bash
# Download artifacts
gh run download <run-id> -R msfttoler/azure-cis -D ./results/

# Open report in browser
open results/cis-evidence-demo/index.html
```

### Example: Parse JSON Results

```bash
# Get compliance score
jq '.summary.score' results/cis-evidence-demo/compliance.json

# List failed findings
jq '.findings[] | select(.status=="fail") | {id, title, remediation}' \
  results/cis-evidence-demo/compliance.json
```

---

## Workflows Reference

### 1. Deploy Infrastructure (`01-deploy-infrastructure.yml`)

**When to use:**
- Initial setup
- Redeploying after cleanup
- Adding new resources

**Inputs:**
- `environment`: `demo` | `dev` | `test` | `prod`
- `location`: Azure region (`eastus`, `westus`, etc.)
- `deploy_demo_vms`: Create VMs for scanning?
- `cleanup_on_failure`: Auto-delete on error?

**Outputs:**
- Resource Group name
- Storage Account name
- Key Vault name
- Demo VM details

---

### 2. E2E Demo (`02-demo-end-to-end.yml`)

**When to use:**
- Full end-to-end demonstration
- Testing the entire audit pipeline

**Inputs:**
- `environment`: Target environment (choice: demo|dev|test|prod; default `demo`)
- `location`: Azure region for infra deployment (default `eastus`)
- `deploy_infra`: Deploy demo resources first? (boolean, default `true`)
- `include_guest_os`: Also audit guest OS? (boolean, default `false`; **requires** ephemeral self-hosted runners inside the VNet)
- `min_score`: Minimum compliance score (%) for the gate (string, default `"70"`)
- `report_only`: Observability mode — publish findings but do not fail the run (boolean, default `true`)
- `cleanup_after`: Delete demo resources after completion? (boolean, default `false`)

**Outputs:**
- Compliance report (JSON)
- HTML report
- SARIF for GitHub Security tab
- Evidence artifacts

---

### 3. On-Demand Audit (`cis-audit-dispatch.yml`)

**When to use:**
- Re-run audits on existing infrastructure
- Test specific scopes or profiles
- Investigate compliance issues

---

## Troubleshooting

### OIDC Federation Not Working

**Error:** `AADSTS700016: Application with identifier 'xxxx' was not found`

**Solution:**
```bash
# Verify the app exists
az ad app list --display-name "cis-audit-demo" -o json

# Verify the federated credential
az ad app federated-credential list --id <app-id> -o json

# Check the subject format
# Should be: repo:msfttoler/azure-cis:environment:demo
```

### GitHub Secrets Not Found

**Error:** `AZURE_CLIENT_ID is not set in the environment`

**Solution:**
1. Verify secrets are set:
   ```bash
   gh secret list --env demo -R msfttoler/azure-cis
   ```

2. Ensure the workflow has the correct environment:
   ```yaml
   jobs:
     job1:
       environment:
         name: demo  # <-- Must match
   ```

### VMs Not Being Scanned

**Error:** `No hosts match` when running guest-OS audit

**Solution:**
1. Check VM tags:
   ```bash
   az vm list -g cis-cis-demo-rg --query "[].{name:name, tags:tags}" -o json
   ```

2. Verify SSH key is configured:
   ```bash
   # SSH public key must be in GitHub Secrets as SSH_PUBLIC_KEY
   gh secret view SSH_PUBLIC_KEY --env demo -R msfttoler/azure-cis
   ```

3. Check Network Security Group allows SSH (port 22):
   ```bash
   az network nsg rule list -g cis-cis-demo-rg \
     --nsg-name cis-cis-nsg \
     --query "[?name=='AllowSSH']"
   ```

### Bicep Deployment Validation Fails

**Error:** `The template is not valid`

**Solution:**
```bash
# Validate Bicep locally
az bicep build --file infra/main.bicep

# Test what-if (shows changes without deploying)
az deployment sub what-if \
  --template-file infra/main.bicep \
  --location eastus \
  --parameters environment=demo deployDemoVMs=true sshPublicKey=""
```

### Storage Account Already Exists

**Error:** `The storage account name is already taken`

**Solution:**
The storage account name includes a hash of the resource group ID. If you're redeploying:

```bash
# Use a different environment name
./scripts/setup/quick-deploy.sh \
  --repo "msfttoler/azure-cis" \
  --environment "demo2"  # <-- Different name
```

Or delete the existing resource group:

```bash
az group delete --name cis-cis-demo-rg --yes --no-wait
```

### Reports Not Generating

**Error:** `compliance-report.json not found in merge step`

**Solution:**
1. Check if audits completed:
   ```bash
   # Download the job log
   gh run view <run-id> --log -R msfttoler/azure-cis | tail -100
   ```

2. Verify Python scripts:
   ```bash
   python3 scripts/merge_reports.py --help
   python3 scripts/goss_to_sarif.py --help
   ```

---

## Cleanup

### Delete Demo Resources

```bash
# Delete the resource group (all resources)
az group delete --name cis-cis-demo-rg --yes --no-wait

# Or via workflow input
gh workflow run 02-demo-end-to-end.yml \
  -R msfttoler/azure-cis \
  -f cleanup_after=true
```

### Delete OIDC App

```bash
# Delete the app registration
az ad app delete --id <app-id>
```

### Delete GitHub Environment Secrets

```bash
# Via CLI
gh secret delete AZURE_CLIENT_ID --env demo -R msfttoler/azure-cis
gh secret delete AZURE_TENANT_ID --env demo -R msfttoler/azure-cis
gh secret delete AZURE_SUBSCRIPTION_ID --env demo -R msfttoler/azure-cis

# Or via GitHub UI: Settings → Environments → demo → Secrets
```

---

## Next Steps

### For Production Deployment

1. **Create separate environments** (`dev`, `test`, `prod`) with their own:
   - OIDC federated apps
   - Resource groups
   - Key Vaults
   - Compliance thresholds

2. **Enable scheduled audits:**
   ```yaml
   # .github/workflows/cis-audit-scheduled.yml
   on:
     schedule:
       - cron: "0 2 * * *"  # Daily at 2 AM UTC
   ```

3. **Set up alerts:**
   - Configure Application Insights alerts
   - Integrate with Teams/Slack for notifications
   - Add branch protection rules gated on audit results

4. **Customize compliance profiles:**
   - Edit `config/benchmarks.yaml` for your baselines
   - Add waivers in `config/waivers.yaml`
   - Adjust thresholds in `config/thresholds.yaml`

### For Advanced Use

- **Remediation workflow**: Create a parallel workflow to fix non-compliant resources
- **Cost optimization**: Analyze audit results to identify cost savings
- **Multi-region**: Deploy to multiple regions and aggregate results
- **Custom rules**: Add your own Ansible roles for domain-specific checks

---

## Support

For issues or questions:

1. Check the [troubleshooting section](#troubleshooting) above
2. Review [docs/](../docs) for detailed architecture documentation
3. Check GitHub Actions logs: https://github.com/msfttoler/azure-cis
4. Open an issue: https://github.com/msfttoler/azure-cis/issues

---

## FAQ

**Q: Is this production-ready?**
A: The framework is production-ready, but the demo uses simplified settings. For prod:
   - Enable network isolation (private VNets, Private Link)
   - Use managed identities instead of federated apps
   - Add approval gates and audit logging
   - Integrate with SOAR/SIEM

**Q: Can I audit my own VMs?**
A: Yes! Tag any VM with `cis_scan=true` and `cis_profile=<rhel9|ubuntu22|windows2022>`, and the audit will include it.

**Q: How much does this cost?**
A: For a demo:
   - 2 Standard B2s VMs: ~$30/month
   - Storage Account: ~$0.50/month
   - Key Vault: ~$0.60/month
   - **Total: ~$31/month**
   
   Cleanup after demo to avoid ongoing charges.

**Q: Can I customize the compliance rules?**
A: Yes! Modify the Ansible roles in `ansible/` and the control definitions in `config/cis-azure-controls.yaml`.

---

Happy auditing! 🚀
