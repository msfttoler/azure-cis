// Storage account for CIS audit evidence and reports

@description('Resource name prefix')
param namePrefix string

@description('Environment')
param environment string

@description('Location')
param location string

var storageAccountName = '${namePrefix}cis${environment}sa${uniqueString(resourceGroup().id)}'

// Storage account (GPv2 with blob + files)
resource storageAccount 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: storageAccountName
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
  }
  tags: {
    environment: environment
    purpose: 'cis-audit-evidence'
  }
}

// Blob service
resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-01-01' = {
  parent: storageAccount
  name: 'default'
}

// Container for evidence bundles
resource evidenceContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = {
  parent: blobService
  name: 'cis-evidence'
  properties: {
    publicAccess: 'None'
  }
}

// Container for reports (HTML, SARIF, JUnit)
resource reportsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = {
  parent: blobService
  name: 'cis-reports'
  properties: {
    publicAccess: 'None'
  }
}

// Container for inventory artifacts
resource inventoryContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = {
  parent: blobService
  name: 'cis-inventory'
  properties: {
    publicAccess: 'None'
  }
}

// File service + share for Ansible cache (optional, for runners)
resource fileService 'Microsoft.Storage/storageAccounts/fileServices@2023-01-01' = {
  parent: storageAccount
  name: 'default'
}

resource fileShare 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-01-01' = {
  parent: fileService
  name: 'ansible-cache'
  properties: {
    shareQuota: 100
  }
}

output storageAccountId string = storageAccount.id
output storageAccountName string = storageAccount.name
// Note: no connection-string output. Evidence access uses Entra ID + RBAC
// (Storage Blob Data Contributor on the audit identity), so account keys are
// never surfaced in deployment outputs.
