// Main infrastructure for CIS audit deployment to Azure
// Deploys: Resource Group, Storage, Key Vault, Log Analytics, demo VMs

targetScope = 'subscription'

@description('Environment name (dev, test, prod)')
param environment string = 'demo'

@description('Azure region')
param location string = 'eastus'

@description('Resource name prefix')
param namePrefix string = 'cis'

@description('Admin username for VMs')
param adminUsername string = 'azureuser'

@description('SSH public key for VMs (paste your public key)')
param sshPublicKey string = ''

@description('Deploy demo VMs for testing')
param deployDemoVMs bool = true

@description('Number of demo VMs to create')
param demoVMCount int = 2

// ============================================================================
// Resource Group
// ============================================================================

resource rg 'Microsoft.Resources/resourceGroups@2021-04-01' = {
  name: '${namePrefix}-cis-${environment}-rg'
  location: location
  tags: {
    environment: environment
    purpose: 'cis-audit'
    managed_by: 'github-actions'
  }
}

// ============================================================================
// Storage Account for evidence & reports
// ============================================================================

module storage './modules/storage.bicep' = {
  scope: rg
  name: 'storageModule'
  params: {
    namePrefix: namePrefix
    environment: environment
    location: location
  }
}

// ============================================================================
// Key Vault for audit SSH keys & secrets
// ============================================================================

module keyVault './modules/keyvault.bicep' = {
  scope: rg
  name: 'keyVaultModule'
  params: {
    namePrefix: namePrefix
    environment: environment
    location: location
    storageAccountId: storage.outputs.storageAccountId
  }
}

// ============================================================================
// Log Analytics & Application Insights
// ============================================================================

module monitoring './modules/monitoring.bicep' = {
  scope: rg
  name: 'monitoringModule'
  params: {
    namePrefix: namePrefix
    environment: environment
    location: location
  }
}

// ============================================================================
// Virtual Network (for self-hosted runners & demo VMs)
// ============================================================================

module network './modules/network.bicep' = {
  scope: rg
  name: 'networkModule'
  params: {
    namePrefix: namePrefix
    environment: environment
    location: location
  }
}

// ============================================================================
// Demo VMs (Linux & Windows for CIS scanning)
// ============================================================================

module demoVMs './modules/demo-vms.bicep' = if (deployDemoVMs) {
  scope: rg
  name: 'demoVMsModule'
  params: {
    namePrefix: namePrefix
    environment: environment
    location: location
    adminUsername: adminUsername
    sshPublicKey: sshPublicKey
    vmCount: demoVMCount
    vnetId: network.outputs.vnetId
    subnetId: network.outputs.subnetId
    keyVaultId: keyVault.outputs.keyVaultId
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
  }
}

// ============================================================================
// Outputs
// ============================================================================

@description('Resource Group name')
output resourceGroupName string = rg.name

@description('Resource Group ID')
output resourceGroupId string = rg.id

@description('Storage Account name')
output storageAccountName string = storage.outputs.storageAccountName

@description('Storage Account connection string')
output storageAccountConnectionString string = storage.outputs.connectionString

@description('Key Vault name')
output keyVaultName string = keyVault.outputs.keyVaultName

@description('Key Vault resource ID')
output keyVaultId string = keyVault.outputs.keyVaultId

@description('Log Analytics Workspace ID')
output workspaceId string = monitoring.outputs.workspaceId

@description('Virtual Network ID')
output vnetId string = network.outputs.vnetId

@description('Demo VMs created')
output demoVMCount int = deployDemoVMs ? demoVMCount : 0

@description('Demo VM resource IDs')
output demoVMIds array = deployDemoVMs ? demoVMs.outputs.vmIds : []

@description('Demo VM names')
output demoVMNames array = deployDemoVMs ? demoVMs.outputs.vmNames : []
