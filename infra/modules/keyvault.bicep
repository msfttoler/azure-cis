// Key Vault for audit SSH keys and secrets

@description('Resource name prefix')
param namePrefix string

@description('Environment')
param environment string

@description('Location')
param location string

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
    // Purge protection is intentionally disabled for the demo so the resource
    // group can be fully torn down and re-created (cleanup runs `az keyvault
    // purge`). Enable purge protection for production environments.
    enablePurgeProtection: false
    publicNetworkAccess: 'Enabled' // For demos; restrict via firewall in prod
  }
  tags: {
    environment: environment
    purpose: 'cis-audit-secrets'
  }
}

// Role assignments (e.g. Key Vault Secrets User) are granted to the GitHub
// Actions OIDC principal by the setup scripts after the Entra app is created,
// because the principalId is not known at template-deploy time. See
// scripts/setup/create-oidc-federated-app.sh.

output keyVaultId string = keyVault.id
output keyVaultName string = keyVault.name
output keyVaultUri string = keyVault.properties.vaultUri
