// Demo VMs for CIS audit testing (mixed Linux/Windows)

@description('Resource name prefix')
param namePrefix string

@description('Environment')
param environment string

@description('Location')
param location string

@description('Admin username')
param adminUsername string

@description('SSH public key')
param sshPublicKey string

@description('Number of demo VMs')
param vmCount int = 2

@description('VNet ID')
param vnetId string

@description('Subnet ID')
param subnetId string

@description('Key Vault ID')
param keyVaultId string

@description('Log Analytics Workspace ID')
param logAnalyticsWorkspaceId string

var linuxImagePublisher = 'Canonical'
var linuxImageOffer = 'ubuntu-22.04-lts'
var linuxImageSku = 'server'
var windowsImagePublisher = 'MicrosoftWindowsServer'
var windowsImageOffer = 'WindowsServer'
var windowsImageSku = '2022-Datacenter'

// Create mix of Linux and Windows VMs
resource nics 'Microsoft.Network/networkInterfaces@2023-05-01' = [for i in range(0, vmCount): {
  name: '${namePrefix}-cis-nic-${i}'
  location: location
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          subnet: {
            id: subnetId
          }
          privateIPAllocationMethod: 'Dynamic'
          publicIPAddress: (i == 0) ? {
            id: publicIPs[i].id
          } : null
        }
      }
    ]
  }
  tags: {
    environment: environment
    cis_scan: 'true'
    cis_profile: (i % 2 == 0) ? 'ubuntu22' : 'windows2022'
  }
}]

resource publicIPs 'Microsoft.Network/publicIPAddresses@2023-05-01' = [for i in range(0, vmCount): {
  name: '${namePrefix}-cis-pip-${i}'
  location: location
  properties: {
    publicIPAllocationMethod: 'Static'
  }
  tags: {
    environment: environment
  }
}]

// Linux VMs (even indices)
resource linuxVMs 'Microsoft.Compute/virtualMachines@2023-07-01' = [for i in range(0, vmCount): if (i % 2 == 0) {
  name: '${namePrefix}-cis-linux-${i}'
  location: location
  properties: {
    hardwareProfile: {
      vmSize: 'Standard_B2s'
    }
    osProfile: {
      computerName: '${namePrefix}-linux-${i}'
      adminUsername: adminUsername
      linuxConfiguration: {
        disablePasswordAuthentication: true
        ssh: {
          publicKeys: [
            {
              path: '/home/${adminUsername}/.ssh/authorized_keys'
              keyData: sshPublicKey
            }
          ]
        }
      }
    }
    storageProfile: {
      imageReference: {
        publisher: linuxImagePublisher
        offer: linuxImageOffer
        sku: linuxImageSku
        version: 'latest'
      }
      osDisk: {
        createOption: 'FromImage'
        managedDisk: {
          storageAccountType: 'Premium_LRS'
        }
      }
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nics[i].id
          properties: {
            primary: true
          }
        }
      ]
    }
  }
  tags: {
    environment: environment
    cis_scan: 'true'
    cis_profile: 'ubuntu22'
    os_type: 'linux'
  }
}]

// Windows VMs (odd indices)
resource windowsVMs 'Microsoft.Compute/virtualMachines@2023-07-01' = [for i in range(0, vmCount): if (i % 2 == 1) {
  name: '${namePrefix}-cis-windows-${i}'
  location: location
  properties: {
    hardwareProfile: {
      vmSize: 'Standard_B2s'
    }
    osProfile: {
      computerName: '${namePrefix}-win-${i}'
      adminUsername: adminUsername
      adminPassword: guid(resourceGroup().id, 'windows-${i}')
    }
    storageProfile: {
      imageReference: {
        publisher: windowsImagePublisher
        offer: windowsImageOffer
        sku: windowsImageSku
        version: 'latest'
      }
      osDisk: {
        createOption: 'FromImage'
        managedDisk: {
          storageAccountType: 'Premium_LRS'
        }
      }
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nics[i].id
          properties: {
            primary: true
          }
        }
      ]
    }
  }
  tags: {
    environment: environment
    cis_scan: 'true'
    cis_profile: 'windows2022'
    os_type: 'windows'
  }
}]

// Outputs
output vmIds array = [for i in range(0, vmCount): (i % 2 == 0) ? linuxVMs[i].id : windowsVMs[i].id]
output vmNames array = [for i in range(0, vmCount): (i % 2 == 0) ? linuxVMs[i].name : windowsVMs[i].name]
