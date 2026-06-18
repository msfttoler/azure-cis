#!/bin/bash
#
# setup-github-secrets.sh
#
# Configures GitHub Secrets for a specific environment.
# Requires gh CLI and authentication.
#
# Usage:
#   ./scripts/setup/setup-github-secrets.sh \
#     --repo msfttoler/azure-cis \
#     --environment demo \
#     --client-id <id> \
#     --tenant-id <id> \
#     --subscription-id <id>

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Defaults
REPO=""
ENVIRONMENT="demo"
CLIENT_ID=""
TENANT_ID=""
SUBSCRIPTION_ID=""
SSH_PUBLIC_KEY=""

# Parse arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --repo) REPO="$2"; shift 2 ;;
    --environment) ENVIRONMENT="$2"; shift 2 ;;
    --client-id) CLIENT_ID="$2"; shift 2 ;;
    --tenant-id) TENANT_ID="$2"; shift 2 ;;
    --subscription-id) SUBSCRIPTION_ID="$2"; shift 2 ;;
    --ssh-public-key) SSH_PUBLIC_KEY="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

# Validate inputs
if [ -z "$REPO" ] || [ -z "$CLIENT_ID" ] || [ -z "$TENANT_ID" ] || [ -z "$SUBSCRIPTION_ID" ]; then
  echo "❌ Missing required arguments"
  echo ""
  echo "Usage:"
  echo "  $0 --repo <owner/repo> --environment <env> --client-id <id> --tenant-id <id> --subscription-id <id>"
  echo ""
  echo "Example:"
  echo "  $0 --repo msfttoler/azure-cis --environment demo \\"
  echo "     --client-id 12345678-1234-1234-1234-123456789012 \\"
  echo "     --tenant-id 87654321-4321-4321-4321-210987654321 \\"
  echo "     --subscription-id abcdef01-2345-6789-abcd-ef0123456789"
  exit 1
fi

# Check if gh CLI is available
if ! command -v gh &> /dev/null; then
  echo -e "${RED}❌ GitHub CLI (gh) not found${NC}"
  echo "Install from: https://cli.github.com"
  exit 1
fi

echo -e "${BLUE}🔐 Configuring GitHub Secrets${NC}"
echo ""
echo "  Repository:   $REPO"
echo "  Environment:  $ENVIRONMENT"
echo ""

# Ensure the GitHub Environment exists (idempotent). The audit jobs bind to
# `environment: <env>`, which drives the OIDC token subject
# (repo:OWNER/REPO:environment:<env>) and any deployment protection rules.
echo -e "${BLUE}Ensuring environment '$ENVIRONMENT' exists...${NC}"
if gh api -X PUT "repos/$REPO/environments/$ENVIRONMENT" >/dev/null 2>&1; then
  echo -e "${GREEN}✅ Environment ready${NC}"
else
  echo -e "${YELLOW}⚠️  Could not pre-create environment '$ENVIRONMENT' (continuing).${NC}"
fi
echo ""

# IMPORTANT: set REPOSITORY secrets, not environment secrets.
# The workflows reach Azure through a reusable workflow called with
# `secrets: inherit`. A reusable-workflow-calling job cannot declare an
# `environment`, so it can ONLY see/inherit repo (or org) level secrets.
# Environment-scoped secrets are NOT inherited and would fail the run with:
#   "Secret AZURE_CLIENT_ID is required, but not provided while calling".
echo -e "${BLUE}Setting repository secrets...${NC}"

gh secret set AZURE_CLIENT_ID --body "$CLIENT_ID" -R "$REPO"
echo -e "${GREEN}✅ AZURE_CLIENT_ID${NC}"

gh secret set AZURE_TENANT_ID --body "$TENANT_ID" -R "$REPO"
echo -e "${GREEN}✅ AZURE_TENANT_ID${NC}"

gh secret set AZURE_SUBSCRIPTION_ID --body "$SUBSCRIPTION_ID" -R "$REPO"
echo -e "${GREEN}✅ AZURE_SUBSCRIPTION_ID${NC}"

# Optional SSH key
if [ -n "$SSH_PUBLIC_KEY" ]; then
  gh secret set SSH_PUBLIC_KEY \
    --body "$SSH_PUBLIC_KEY" \
    -R "$REPO"
  echo -e "${GREEN}✅ SSH_PUBLIC_KEY${NC}"
fi

echo ""
echo -e "${GREEN}✅ Secrets configured successfully!${NC}"
echo ""
echo "Verify at: https://github.com/$REPO/settings/secrets/actions"
