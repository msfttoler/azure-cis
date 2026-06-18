#!/bin/bash
#
# quick-deploy.sh
#
# One-command deployment: setup infrastructure + run audit + view results
# Handles OIDC, secrets, and kicks off the E2E demo workflow.
#
# Usage:
#   ./scripts/setup/quick-deploy.sh \
#     --repo msfttoler/personal-copilot \
#     --environment demo \
#     --location eastus

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# Defaults
REPO=""
ENVIRONMENT="demo"
LOCATION="eastus"
SKIP_OIDC=false
SKIP_SECRETS=false

# Parse arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --repo) REPO="$2"; shift 2 ;;
    --environment) ENVIRONMENT="$2"; shift 2 ;;
    --location) LOCATION="$2"; shift 2 ;;
    --skip-oidc) SKIP_OIDC=true; shift ;;
    --skip-secrets) SKIP_SECRETS=true; shift ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [ -z "$REPO" ]; then
  echo -e "${RED}❌ Missing --repo argument${NC}"
  echo "Usage: $0 --repo <owner/repo> [--environment <env>] [--location <region>]"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo -e "${CYAN}╔════════════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║         CIS Audit • Quick Deploy to Azure                       ║${NC}"
echo -e "${CYAN}╚════════════════════════════════════════════════════════════════╝${NC}"
echo ""

# Step 1: Check prerequisites
echo -e "${BLUE}📋 Checking Prerequisites...${NC}"

if ! command -v az &> /dev/null; then
  echo -e "${RED}❌ Azure CLI not found${NC}"
  echo "Install from: https://docs.microsoft.com/cli/azure/install-azure-cli"
  exit 1
fi

if ! command -v gh &> /dev/null; then
  echo -e "${RED}❌ GitHub CLI not found${NC}"
  echo "Install from: https://cli.github.com"
  exit 1
fi

if ! az account show &> /dev/null; then
  echo -e "${RED}❌ Not logged into Azure${NC}"
  echo "Run: az login"
  exit 1
fi

echo -e "${GREEN}✅ Prerequisites met${NC}"

# Step 2: Create OIDC Federated App
if [ "$SKIP_OIDC" = false ]; then
  echo ""
  echo -e "${BLUE}🔐 Step 1/4: Setting up GitHub OIDC...${NC}"
  
  APP_NAME="cis-audit-$(date +%s)"
  
  "$SCRIPT_DIR/create-oidc-federated-app.sh" \
    --app-name "$APP_NAME" \
    --github-repo "$REPO" \
    --environment "$ENVIRONMENT" \
    | tee /tmp/oidc-output.txt
  
  # Extract credentials
  CLIENT_ID=$(grep "AZURE_CLIENT_ID" /tmp/oidc-output.txt | tail -1 | awk '{print $NF}')
  TENANT_ID=$(grep "AZURE_TENANT_ID" /tmp/oidc-output.txt | tail -1 | awk '{print $NF}')
  SUBSCRIPTION_ID=$(grep "AZURE_SUBSCRIPTION_ID" /tmp/oidc-output.txt | tail -1 | awk '{print $NF}')
else
  echo ""
  echo -e "${YELLOW}⏭️  Skipping OIDC setup (--skip-oidc)${NC}"
  echo "   Assuming secrets are already configured."
fi

# Step 3: Configure GitHub Secrets
if [ "$SKIP_SECRETS" = false ] && [ -n "${CLIENT_ID:-}" ]; then
  echo ""
  echo -e "${BLUE}🔐 Step 2/4: Configuring GitHub Secrets...${NC}"
  
  # Get SSH public key if available
  SSH_KEY=""
  if [ -f ~/.ssh/id_rsa.pub ]; then
    SSH_KEY=$(cat ~/.ssh/id_rsa.pub)
  fi
  
  "$SCRIPT_DIR/setup-github-secrets.sh" \
    --repo "$REPO" \
    --environment "$ENVIRONMENT" \
    --client-id "$CLIENT_ID" \
    --tenant-id "$TENANT_ID" \
    --subscription-id "$SUBSCRIPTION_ID" \
    ${SSH_KEY:+--ssh-public-key "$SSH_KEY"}
else
  echo ""
  echo -e "${YELLOW}⏭️  Skipping GitHub secrets setup (--skip-secrets)${NC}"
fi

# Step 4: Trigger E2E Workflow
echo ""
echo -e "${BLUE}🚀 Step 3/4: Triggering E2E Demo Workflow...${NC}"

WORKFLOW_RUN=$(gh workflow run 02-demo-end-to-end.yml \
  -R "$REPO" \
  -f environment="$ENVIRONMENT" \
  -f deploy_infra=true \
  -f cleanup_after=false \
  --json databaseId -q '.databaseId')

if [ -n "$WORKFLOW_RUN" ]; then
  echo -e "${GREEN}✅ Workflow started${NC}"
  echo ""
  echo -e "View progress at:"
  echo -e "${CYAN}  https://github.com/$REPO/actions/runs/$WORKFLOW_RUN${NC}"
else
  echo -e "${YELLOW}⚠️  Could not retrieve workflow ID${NC}"
  echo "Check manually at: https://github.com/$REPO/actions"
fi

# Step 5: Summary
echo ""
echo -e "${BLUE}📊 Step 4/4: What's Next${NC}"
echo ""
echo -e "Your CIS Audit deployment is starting! 🎉"
echo ""
echo "The workflow will:"
echo "  1️⃣  Deploy Azure infrastructure (Storage, Key Vault, VMs)"
echo "  2️⃣  Discover resources"
echo "  3️⃣  Run control-plane audit (ARM API scans)"
echo "  4️⃣  Run guest-OS audit (VM compliance checks)"
echo "  5️⃣  Generate reports (JSON, HTML, SARIF)"
echo "  6️⃣  Upload to Security tab"
echo ""
echo "📋 View results:"
echo "  - Security tab: https://github.com/$REPO/security/code-scanning"
echo "  - Artifacts: https://github.com/$REPO/actions/runs/$WORKFLOW_RUN"
echo ""
echo "🔄 Run on-demand audits later with:"
echo "  gh workflow run cis-audit-dispatch.yml -R $REPO -f environment=$ENVIRONMENT"
echo ""
echo "🧹 Cleanup demo resources:"
echo "  az group delete --name cis-cis-demo-rg --yes"
echo ""
