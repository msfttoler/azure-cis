#!/bin/bash
#
# Validate deployment readiness
# Run before triggering workflows to catch issues early

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

CHECKS_PASSED=0
CHECKS_FAILED=0

check() {
  local name="$1"
  local cmd="$2"
  
  echo -n "  $name ... "
  
  if eval "$cmd" &>/dev/null; then
    echo -e "${GREEN}✅${NC}"
    ((CHECKS_PASSED++))
  else
    echo -e "${RED}❌${NC}"
    ((CHECKS_FAILED++))
  fi
}

warn() {
  local name="$1"
  local cmd="$2"
  
  echo -n "  $name ... "
  
  if eval "$cmd" &>/dev/null; then
    echo -e "${GREEN}✅${NC}"
  else
    echo -e "${YELLOW}⚠️ ${NC} (optional)"
  fi
}

echo -e "${BLUE}🔍 Validating Deployment Readiness${NC}"
echo ""

# ============================================================================
# Prerequisites
# ============================================================================
echo -e "${BLUE}Prerequisites${NC}"

check "Azure CLI installed" "command -v az"
check "GitHub CLI installed" "command -v gh"
check "Logged into Azure" "az account show > /dev/null"
check "Authenticated with GitHub" "gh auth status > /dev/null"

# ============================================================================
# Repository
# ============================================================================
echo ""
echo -e "${BLUE}Repository Structure${NC}"

check "Bicep templates exist" "[ -f infra/main.bicep ]"
check "Setup scripts exist" "[ -f scripts/setup/quick-deploy.sh ]"
check "Workflows directory exists" "[ -d .github/workflows ]"
check "Deploy workflow exists" "[ -f .github/workflows/01-deploy-infrastructure.yml ]"
check "E2E workflow exists" "[ -f .github/workflows/02-demo-end-to-end.yml ]"

# ============================================================================
# Bicep Validation
# ============================================================================
echo ""
echo -e "${BLUE}Bicep Validation${NC}"

if command -v az &>/dev/null; then
  check "Bicep syntax valid" "az bicep build --file infra/main.bicep"
fi

# ============================================================================
# GitHub Configuration
# ============================================================================
echo ""
echo -e "${BLUE}GitHub Configuration${NC}"

REPO_INFO=$(gh repo view --json owner,name -q '"\(.owner.login)/\(.name)"' 2>/dev/null || echo "")

if [ -n "$REPO_INFO" ]; then
  echo -e "  Current repo: ${GREEN}$REPO_INFO${NC}"
  
  # Check if environment exists (optional)
  warn "Environment 'demo' may exist" "gh api repos/$REPO_INFO/environments/demo > /dev/null"
else
  echo -e "  ${YELLOW}⚠️  Not in a GitHub repo${NC}"
fi

# ============================================================================
# Azure Configuration
# ============================================================================
echo ""
echo -e "${BLUE}Azure Configuration${NC}"

if command -v az &>/dev/null; then
  TENANT=$(az account show --query tenantId -o tsv 2>/dev/null || echo "")
  SUBSCRIPTION=$(az account show --query id -o tsv 2>/dev/null || echo "")
  
  if [ -n "$TENANT" ]; then
    echo -e "  Tenant ID: ${GREEN}$TENANT${NC}"
    echo -e "  Subscription: ${GREEN}$SUBSCRIPTION${NC}"
  fi
fi

# ============================================================================
# SSH Keys (optional but recommended)
# ============================================================================
echo ""
echo -e "${BLUE}SSH Configuration (Optional)${NC}"

warn "SSH key pair exists" "[ -f ~/.ssh/id_rsa.pub ]"

# ============================================================================
# Summary
# ============================================================================
echo ""
echo -e "${BLUE}Summary${NC}"
echo -e "  Checks passed: ${GREEN}$CHECKS_PASSED${NC}"

if [ $CHECKS_FAILED -gt 0 ]; then
  echo -e "  Checks failed: ${RED}$CHECKS_FAILED${NC}"
  echo ""
  echo -e "${YELLOW}⚠️  Please fix the issues above before deploying.${NC}"
  exit 1
else
  echo -e "  Checks failed: ${GREEN}0${NC}"
  echo ""
  echo -e "${GREEN}✅ Ready to deploy!${NC}"
  echo ""
  echo "Next steps:"
  echo "  1. Create OIDC identity:"
  echo "     ./scripts/setup/create-oidc-federated-app.sh --app-name cis-audit --github-repo YOUR_REPO"
  echo ""
  echo "  2. Or use quick-deploy for everything:"
  echo "     ./scripts/setup/quick-deploy.sh --repo YOUR_REPO --environment demo"
  exit 0
fi
