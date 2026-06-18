// Key Vault for audit SSH keys and secrets

@description('Resource name prefix')
param namePrefix string

@description('Environment')
param environment string

@description('Location')
param location string

@description('Storage Account ID (for RBAC delegation)')
param storageAccountId string

var keyVaultName = '${namePrefix}-cis-${environment}-kv'
var tenantId = subscription().tenantId

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    tenantId: tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    accessPolicies: []
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    enablePurgeProtection: true
    publicNetworkAccess: 'Enabled' // For demos; restrict via firewall in prod
  }
  tags: {
    environment: environment
    purpose: 'cis-audit-secrets'
  }
}

// Built-in role: Key Vault Administrator (for setup)
resource kvAdminRoleAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: keyVault
  name: guid(keyVault.id, 'Key Vault Administrator')
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '00482a5a-887f-4fb3-b363-3b7fe8e74483')
    principalId: ''
    principalType: 'ServicePrincipal'
    // Note: In the workflow, we'll update this with the GitHub Actions principal
  }
}

// Built-in role: Key Vault Secrets User (for audit identity)
// Note: This needs to be granted to the audit identity (GitHub Actions OIDC principal)
// See setup scripts for how to assign this after Entra app is created

output keyVaultId string = keyVault.id
output keyVaultName string = keyVault.name
output keyVaultUri string = keyVault.properties.vaultUri
