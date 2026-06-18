# Quick Start Guide

**Get a production-grade CIS Compliance Audit System running in Azure in < 10 minutes.**

## 🎯 What You'll Get

After following this guide, you'll have:

- ✅ **Infrastructure** deployed to Azure (Storage, Key Vault, VMs, monitoring)
- ✅ **Keyless authentication** via GitHub OIDC (no secrets stored)
- ✅ **Automated audits** running via GitHub Actions
- ✅ **Compliance reports** (SARIF, HTML, JSON) uploaded to GitHub
- ✅ **Security results** visible in GitHub's Security tab

## ⚡ Ultra-Quick (All-in-One Command)

```bash
# 1. Clone repo
git clone https://github.com/msfttoler/personal-copilot.git
cd personal-copilot/actions

# 2. Make scripts executable
chmod +x scripts/setup/*.sh

# 3. Run one command to deploy everything
./scripts/setup/quick-deploy.sh \
  --repo "msfttoler/personal-copilot" \
  --environment "demo" \
  --location "eastus"
```

The script will:
- Create GitHub OIDC federated identity ✅
- Configure GitHub Secrets ✅
- Deploy infrastructure to Azure ✅
- Run E2E audit workflow ✅
- Provide result links ✅

**Total time: 5-10 minutes** (including infrastructure provisioning)

Then:
1. Watch progress: https://github.com/msfttoler/personal-copilot/actions
2. View results: https://github.com/msfttoler/personal-copilot/security/code-scanning
3. Download report: Check the workflow artifacts

---

## 📋 Step-by-Step (Manual)

If you prefer more control:

### Step 1: Prerequisites (2 min)

```bash
# Install required tools
brew install azure-cli gh  # macOS
# or: apt-get install azure-cli gh  # Linux

# Login to Azure
az login

# Authenticate with GitHub
gh auth login
```

### Step 2: Create OIDC Identity (3 min)

```bash
cd personal-copilot/actions

./scripts/setup/create-oidc-federated-app.sh \
  --app-name "cis-audit-demo" \
  --github-repo "msfttoler/personal-copilot" \
  --environment "demo"
```

**Copy the output values** (you'll need them next):
- `AZURE_CLIENT_ID`
- `AZURE_TENANT_ID`
- `AZURE_SUBSCRIPTION_ID`

### Step 3: Add GitHub Secrets (1 min)

```bash
./scripts/setup/setup-github-secrets.sh \
  --repo "msfttoler/personal-copilot" \
  --environment "demo" \
  --client-id "YOUR_CLIENT_ID_FROM_STEP_2" \
  --tenant-id "YOUR_TENANT_ID_FROM_STEP_2" \
  --subscription-id "YOUR_SUBSCRIPTION_ID_FROM_STEP_2"
```

Or manually via GitHub UI:
- Go to: https://github.com/msfttoler/personal-copilot/settings/environments
- Create/select environment: **demo**
- Add 3 secrets with the values from Step 2

### Step 4: Deploy Infrastructure (5 min)

Via GitHub CLI:
```bash
gh workflow run 01-deploy-infrastructure.yml \
  -R msfttoler/personal-copilot \
  -f environment="demo" \
  -f location="eastus" \
  -f deploy_demo_vms=true
```

Or via GitHub UI:
1. Go to: https://github.com/msfttoler/personal-copilot/actions
2. Select: **"Deploy Infrastructure"**
3. Click: **"Run workflow"**
4. Fill in and run

### Step 5: Run E2E Audit (5 min)

```bash
gh workflow run 02-demo-end-to-end.yml \
  -R msfttoler/personal-copilot \
  -f environment="demo" \
  -f deploy_infra=false  # Already deployed in Step 4
```

**Wait for completion and check results!**

---

## 📊 View Results

### Via GitHub Security Tab (Easiest)

1. Go to: https://github.com/msfttoler/personal-copilot/security/code-scanning
2. View SARIF results with interactive drill-down

### Via Artifacts (Full Reports)

1. Go to: https://github.com/msfttoler/personal-copilot/actions
2. Click the completed workflow run
3. Download artifacts:
   - `compliance-reports/report.html` ← Open in browser
   - `compliance-reports/compliance-report.json` ← Raw data

### Via CLI

```bash
# List recent runs
gh run list -R msfttoler/personal-copilot --limit 5

# Download artifacts
gh run download <run-id> -D ./results/

# View summary
jq '.summary' results/compliance-reports/compliance-report.json
```

---

## 🧹 Cleanup

### Delete Demo Resources (Save $$ 💰)

```bash
# Option 1: Via CLI
az group delete --name cis-cis-demo-rg --yes --no-wait

# Option 2: Via Workflow
gh workflow run 02-demo-end-to-end.yml \
  -R msfttoler/personal-copilot \
  -f cleanup_after=true
```

### Delete OIDC App & Secrets

```bash
# Find and delete the Entra app
az ad app list --display-name "cis-audit-demo" --query "[].id" -o tsv | xargs -I {} az ad app delete --id {}

# Delete GitHub secrets
gh secret delete AZURE_CLIENT_ID --env demo -R msfttoler/personal-copilot
gh secret delete AZURE_TENANT_ID --env demo -R msfttoler/personal-copilot
gh secret delete AZURE_SUBSCRIPTION_ID --env demo -R msfttoler/personal-copilot
```

---

## 🔍 What Actually Runs

### Infrastructure Deployment

Creates in your Azure subscription:

| Resource | Purpose |
| --- | --- |
| Resource Group | Container for all resources |
| Storage Account | Store audit evidence & reports |
| Key Vault | Secure secrets |
| Virtual Network | Network isolation |
| 2 Demo VMs | Linux (Ubuntu 22) + Windows Server 2022 |
| Log Analytics | Monitoring & logging |

**Cost:** ~$33/month for demo (delete after to avoid charges)

### Audit Workflow

```
1. Discover Resources
   └─ Find VMs tagged for audit

2. Control Plane Audit (ARM API)
   ├─ Check Storage Account settings
   ├─ Audit NSG rules
   ├─ Verify Key Vault configuration
   └─ ...50+ control plane checks

3. Guest OS Audit (SSH into VMs)
   ├─ Audit SSH daemon config
   ├─ Check file permissions
   ├─ Verify kernel parameters
   └─ ...100+ OS-level checks per profile

4. Report Generation
   ├─ Merge results
   ├─ Generate compliance score
   ├─ Create SARIF for Security tab
   ├─ Create HTML report
   └─ Create JSON evidence bundle

5. Compliance Gate
   └─ Verify score meets threshold
```

---

## 🆘 Troubleshooting

### "OIDC token exchange failed"

**Problem:** Token validation failing in Azure

**Fix:**
```bash
# Verify federated credential exists
az ad app federated-credential list --id <app-id> -o json

# Check subject format matches GitHub
# Should be: repo:msfttoler/personal-copilot:environment:demo
```

### "Secret not found"

**Problem:** GitHub Secrets not accessible in workflow

**Fix:**
```bash
# Verify secrets are set in the right environment
gh secret list --env demo -R msfttoler/personal-copilot

# Ensure workflow has environment configured:
jobs:
  audit:
    environment:
      name: demo  # <-- Must match
```

### "No hosts match / SSH connection timeout"

**Problem:** Can't reach demo VMs

**Fix:**
```bash
# Check VMs have public IPs
az vm list -g cis-cis-demo-rg --show-details -o table

# Verify SSH key is configured
gh secret view SSH_PUBLIC_KEY --env demo -R msfttoler/personal-copilot

# Check NSG allows SSH
az network nsg rule list -g cis-cis-demo-rg --nsg-name cis-cis-nsg | grep SSH
```

### "Resources already exist"

**Problem:** Storage account name or other resource already taken

**Fix:**
```bash
# Use different environment name
./scripts/setup/quick-deploy.sh \
  --repo "msfttoler/personal-copilot" \
  --environment "demo2"  # <-- Different name

# Or clean up old resources
az group delete --name cis-cis-demo-rg --yes
```

---

## ✨ Next Steps

### For Your First Run

1. ✅ Run the quick-deploy script
2. ✅ Watch the workflow complete
3. ✅ View results in Security tab
4. ✅ Download HTML report
5. ✅ Cleanup demo resources

### For Ongoing Use

- **Add more VMs:** Tag them with `cis_scan=true` + `cis_profile=ubuntu22|rhel9|windows2022`
- **Scheduled audits:** Edit `.github/workflows/cis-audit-scheduled.yml` for nightly runs
- **Integrate alerts:** Connect to Teams/Slack via Application Insights
- **Customize rules:** Modify `config/benchmarks.yaml`

### For Production

- Deploy to separate environments (dev/test/prod)
- Add network isolation (Private Link, NSGs)
- Enable audit logging (Log Analytics, Diagnostic Settings)
- Set up approval gates
- Integrate with your SOAR/SIEM

---

## 📚 Documentation

For more details, see:

- **[DEPLOY.md](DEPLOY.md)** — Full deployment guide with all workflows
- **[docs/](docs/)** — 10-part architecture deep-dive
- **[infra/README.md](infra/README.md)** — Infrastructure as Code details
- **[README.md](README.md)** — System overview

---

## 🎉 You're All Set!

**Your CIS Compliance Audit System is now:**
- ✅ Deployed to Azure
- ✅ Running automated scans
- ✅ Publishing results to GitHub Security
- ✅ Gating on compliance thresholds

**Happy auditing!** 🚀

---

## FAQ

**Q: Does this store my secrets?**
A: No! Everything uses GitHub OIDC keyless auth. No secrets are stored anywhere.

**Q: Can I run this on my own VMs?**
A: Yes! Tag any VM with `cis_scan=true` and it will be included in audits.

**Q: How often should I audit?**
A: Run weekly/daily via scheduled workflow for continuous compliance. Edit `.github/workflows/cis-audit-scheduled.yml`.

**Q: What's the cost?**
A: ~$33/month for the demo. Delete resources after testing to save money.

**Q: Can I customize the compliance checks?**
A: Yes! Modify Ansible roles in `ansible/` and controls in `config/cis-azure-controls.yaml`.

---

**Questions?** Open an issue or check the full docs! 🙋
