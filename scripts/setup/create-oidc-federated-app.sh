#!/bin/bash
#
# create-oidc-federated-app.sh
#
# Creates an Azure Entra ID app with GitHub OIDC federation for keyless CI/CD.
# This enables GitHub Actions to authenticate to Azure without storing secrets.
#
# Usage:
#   ./scripts/setup/create-oidc-federated-app.sh \
#     --app-name "cis-audit-demo" \
#     --github-repo "msfttoler/azure-cis" \
#     --environment "demo" \
#     --subscription "sub-id"

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Defaults
ENVIRONMENT="demo"
TENANT_ID=""
SUBSCRIPTION_ID=""
APP_DISPLAY_NAME=""
GITHUB_REPO=""
GITHUB_ORG=""

# Parse arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --app-name) APP_DISPLAY_NAME="$2"; shift 2 ;;
    --github-repo) GITHUB_REPO="$2"; shift 2 ;;
    --environment) ENVIRONMENT="$2"; shift 2 ;;
    --tenant-id) TENANT_ID="$2"; shift 2 ;;
    --subscription-id) SUBSCRIPTION_ID="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

# Validate inputs
if [ -z "$APP_DISPLAY_NAME" ] || [ -z "$GITHUB_REPO" ]; then
  echo "❌ Missing required arguments"
  echo ""
  echo "Usage:"
  echo "  $0 --app-name <name> --github-repo <org/repo> [--environment <env>]"
  echo ""
  echo "Example:"
  echo "  $0 --app-name cis-audit-demo --github-repo msfttoler/azure-cis --environment demo"
  exit 1
fi

# Get current context if not specified
if [ -z "$TENANT_ID" ]; then
  TENANT_ID=$(az account show --query tenantId -o tsv)
fi

if [ -z "$SUBSCRIPTION_ID" ]; then
  SUBSCRIPTION_ID=$(az account show --query id -o tsv)
fi

GITHUB_ORG=$(echo "$GITHUB_REPO" | cut -d'/' -f1)
GITHUB_REPO_NAME=$(echo "$GITHUB_REPO" | cut -d'/' -f2)

echo -e "${BLUE}🔐 Creating GitHub OIDC Federated App${NC}"
echo ""
echo "  App Name:        $APP_DISPLAY_NAME"
echo "  GitHub Repo:     $GITHUB_REPO"
echo "  Environment:     $ENVIRONMENT"
echo "  Tenant ID:       $TENANT_ID"
echo "  Subscription ID: $SUBSCRIPTION_ID"
echo ""

# Step 1: Create Entra ID App
echo -e "${BLUE}1️⃣  Creating Entra ID App${NC}"

APP_ID=$(az ad app create \
  --display-name "$APP_DISPLAY_NAME" \
  --query appId \
  -o tsv)

echo -e "${GREEN}✅ Created app with ID: $APP_ID${NC}"

# Step 2: Create Service Principal
echo ""
echo -e "${BLUE}2️⃣  Creating Service Principal${NC}"

SP_ID=$(az ad sp create --id "$APP_ID" --query id -o tsv)
echo -e "${GREEN}✅ Created service principal with ID: $SP_ID${NC}"

# Step 3: Create Federated Credential
echo ""
echo -e "${BLUE}3️⃣  Creating Federated Credential${NC}"

SUBJECT="repo:${GITHUB_ORG}/${GITHUB_REPO_NAME}:environment:${ENVIRONMENT}"

az ad app federated-credential create \
  --id "$APP_ID" \
  --parameters "{
    \"name\": \"gh-${ENVIRONMENT}-env\",
    \"issuer\": \"https://token.actions.githubusercontent.com\",
    \"subject\": \"$SUBJECT\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }" \
  --output none

echo -e "${GREEN}✅ Created federated credential${NC}"
echo "  Subject: $SUBJECT"

# Step 4: Grant minimal RBAC roles
echo ""
echo -e "${BLUE}4️⃣  Assigning RBAC Roles${NC}"

SCOPE="/subscriptions/$SUBSCRIPTION_ID"

# Reader role
az role assignment create \
  --assignee "$APP_ID" \
  --role "Reader" \
  --scope "$SCOPE" \
  --output none

echo -e "${GREEN}✅ Assigned Reader role${NC}"

# Security Reader role
az role assignment create \
  --assignee "$APP_ID" \
  --role "Security Reader" \
  --scope "$SCOPE" \
  --output none

echo -e "${GREEN}✅ Assigned Security Reader role${NC}"

# Step 5: Find or create Key Vault and assign role
echo ""
echo -e "${BLUE}5️⃣  Setting up Key Vault Access${NC}"

KV_NAME=$(az keyvault list --query "[?tags.purpose=='cis-audit-secrets'].name" -o tsv | head -1)

if [ -n "$KV_NAME" ]; then
  KV_ID=$(az keyvault show --name "$KV_NAME" --query id -o tsv)
  
  az role assignment create \
    --assignee "$APP_ID" \
    --role "Key Vault Secrets User" \
    --scope "$KV_ID" \
    --output none
  
  echo -e "${GREEN}✅ Assigned Key Vault Secrets User on $KV_NAME${NC}"
else
  echo -e "${YELLOW}⚠️  Key Vault not found. Skipping Key Vault RBAC.${NC}"
  echo "   You can manually assign this after creating the Key Vault."
fi

# Output for GitHub
echo ""
echo -e "${GREEN}✅ OIDC Setup Complete!${NC}"
echo ""
echo -e "${BLUE}📋 Add these as REPOSITORY secrets (${BLUE}https://github.com/$GITHUB_REPO/settings/secrets/actions${NC})${NC}"
echo ""
echo "  AZURE_CLIENT_ID:       $APP_ID"
echo "  AZURE_TENANT_ID:       $TENANT_ID"
echo "  AZURE_SUBSCRIPTION_ID: $SUBSCRIPTION_ID"
echo ""
echo "Repo-level (not environment) secrets are required: the workflows call a"
echo "reusable workflow with 'secrets: inherit', and that pattern cannot read"
echo "environment-scoped secrets. The '$ENVIRONMENT' environment is still used"
echo "for the OIDC token subject (repo:$GITHUB_REPO:environment:$ENVIRONMENT)."
echo ""
echo "To add via GitHub CLI:"
echo "  gh secret set AZURE_CLIENT_ID -b '$APP_ID' -R $GITHUB_REPO"
echo "  gh secret set AZURE_TENANT_ID -b '$TENANT_ID' -R $GITHUB_REPO"
echo "  gh secret set AZURE_SUBSCRIPTION_ID -b '$SUBSCRIPTION_ID' -R $GITHUB_REPO"
echo ""
echo "Optional (for SSH-based guest OS audits):"
echo "  SSH_PUBLIC_KEY (multiline) - base64 encoded private key as GitHub secret"
echo ""
echo -e "${YELLOW}📝 Note:${NC} You may also want to set SSH_PUBLIC_KEY for demo VM provisioning"
echo "     Set the public key of your SSH pair."
