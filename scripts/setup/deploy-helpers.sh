#!/bin/bash
#
# Makefile-style deployment helpers for quick commands
# Place in root of repo for easy access
#
# Usage:
#   source scripts/setup/deploy-helpers.sh
#   deploy-demo-quick
#   show-workflow-status
#   download-results <run-id>

# Colors
_RED='\033[0;31m'
_GREEN='\033[0;32m'
_YELLOW='\033[1;33m'
_BLUE='\033[0;34m'
_CYAN='\033[0;36m'
_NC='\033[0m'

# Defaults
REPO="${GITHUB_REPO:-msfttoler/azure-cis}"
ENVIRONMENT="${CIS_ENV:-demo}"
LOCATION="${CIS_LOCATION:-eastus}"

# ============================================================================
# Helper: deploy-demo-quick
# ============================================================================
# One-command deploy: infrastructure + E2E audit
deploy-demo-quick() {
  local env="${1:-$ENVIRONMENT}"
  
  echo -e "${_BLUE}🚀 Quick Deploy ($env)${_NC}"
  
  gh workflow run 02-demo-end-to-end.yml \
    -R "$REPO" \
    -f environment="$env" \
    -f deploy_infra=true \
    -f cleanup_after=false
  
  echo -e "${_GREEN}✅ Workflow triggered${_NC}"
  show-workflow-status "$env"
}

# ============================================================================
# Helper: deploy-infra-only
# ============================================================================
deploy-infra-only() {
  local env="${1:-$ENVIRONMENT}"
  local loc="${2:-$LOCATION}"
  
  echo -e "${_BLUE}🏗️  Deploying Infrastructure ($env @ $loc)${_NC}"
  
  gh workflow run 01-deploy-infrastructure.yml \
    -R "$REPO" \
    -f environment="$env" \
    -f location="$loc" \
    -f deploy_demo_vms=true \
    -f cleanup_on_failure=false
  
  echo -e "${_GREEN}✅ Deployment triggered${_NC}"
  show-workflow-status "$env"
}

# ============================================================================
# Helper: show-workflow-status
# ============================================================================
show-workflow-status() {
  local env="${1:-$ENVIRONMENT}"
  
  echo ""
  echo -e "${_CYAN}Latest runs:${_NC}"
  gh run list -R "$REPO" --limit 5 -q "select(.event == \"workflow_dispatch\" && .name | contains(\"Demo\")) | {status: .status, conclusion: .conclusion, name: .name, createdAt: .created_at}" --json status,conclusion,name,createdAt
}

# ============================================================================
# Helper: download-results
# ============================================================================
download-results() {
  local run_id="$1"
  
  if [ -z "$run_id" ]; then
    echo -e "${_RED}❌ Usage: download-results <run-id>${_NC}"
    return 1
  fi
  
  local outdir="./results-$run_id"
  
  echo -e "${_BLUE}📥 Downloading artifacts from run $run_id${_NC}"
  mkdir -p "$outdir"
  
  gh run download "$run_id" -R "$REPO" -D "$outdir/"
  
  echo -e "${_GREEN}✅ Downloaded to $outdir${_NC}"
  echo ""
  echo "Contents:"
  ls -lh "$outdir/"
}

# ============================================================================
# Helper: view-html-report
# ============================================================================
view-html-report() {
  local run_id="$1"

  if [ -z "$run_id" ]; then
    echo -e "${_RED}❌ Usage: view-html-report <run-id>${_NC}"
    return 1
  fi

  local outdir="./results-$run_id"

  if [ ! -d "$outdir" ]; then
    echo -e "${_YELLOW}⚠️  Artifacts not found. Downloading...${_NC}"
    download-results "$run_id"
  fi

  # The reusable engine publishes the dashboard as index.html inside the
  # cis-evidence-<env> artifact.
  local report
  report="$(find "$outdir" -name 'index.html' -print -quit 2>/dev/null || true)"

  if [ -n "$report" ] && [ -f "$report" ]; then
    echo -e "${_BLUE}📖 Opening $report${_NC}"
    open "$report"  # macOS
    # on linux: xdg-open "$report"
    # on windows: start "$report"
  else
    echo -e "${_RED}❌ No index.html found under $outdir${_NC}"
    return 1
  fi
}

# ============================================================================
# Helper: cleanup-demo
# ============================================================================
cleanup-demo() {
  local env="${1:-$ENVIRONMENT}"
  
  echo -e "${_YELLOW}🧹 Cleaning up demo ($env)${_NC}"
  
  # Delete resource group
  local rg="cis-cis-${env}-rg"
  
  echo "Deleting resource group: $rg"
  az group delete --name "$rg" --yes --no-wait
  
  echo -e "${_GREEN}✅ Cleanup initiated${_NC}"
}

# ============================================================================
# Helper: show-resources
# ============================================================================
show-resources() {
  local env="${1:-$ENVIRONMENT}"
  
  echo -e "${_BLUE}📋 Resources in $env environment${_NC}"
  
  az group list \
    --query "[?contains(name, 'cis-$env')].{name:name, location:location, createdTime:tags.created}" \
    -o table
  
  echo ""
  echo "VMs:"
  az vm list \
    --query "[?tags.environment=='$env'].{name:name, os:storageProfile.osDisk.osType, cis_profile:tags.cis_profile}" \
    -o table
}

# ============================================================================
# Export helpers
# ============================================================================
export -f deploy-demo-quick
export -f deploy-infra-only
export -f show-workflow-status
export -f download-results
export -f view-html-report
export -f cleanup-demo
export -f show-resources

echo -e "${_GREEN}✅ Deployment helpers loaded${_NC}"
echo ""
echo "Available commands:"
echo "  deploy-demo-quick                # One-command E2E deploy"
echo "  deploy-infra-only [env] [loc]    # Deploy infrastructure only"
echo "  show-workflow-status [env]       # Show latest workflow runs"
echo "  download-results <run-id>        # Download artifacts"
echo "  view-html-report <run-id>        # Download & open HTML report"
echo "  cleanup-demo [env]               # Delete demo resources"
echo "  show-resources [env]             # List resources in environment"
echo ""
echo "Examples:"
echo "  deploy-demo-quick demo"
echo "  download-results 1234567890"
echo "  view-html-report 1234567890"
