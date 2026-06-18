# Infrastructure as Code for CIS Compliance Audit

This directory contains the Bicep templates for deploying the complete Azure infrastructure needed to run CIS compliance audits.

## Quick Reference

| Template | Purpose |
| --- | --- |
| **main.bicep** | Orchestrator: deploys all modules |
| **modules/storage.bicep** | Storage Account (evidence, reports) |
| **modules/keyvault.bicep** | Key Vault (audit secrets) |
| **modules/monitoring.bicep** | Log Analytics + Application Insights |
| **modules/network.bicep** | Virtual Network + NSG |
| **modules/demo-vms.bicep** | Demo VMs (Linux + Windows) |

## Deployment

### Via GitHub Actions (Recommended)

```bash
gh workflow run 01-deploy-infrastructure.yml \
  -R msfttoler/personal-copilot \
  -f environment="demo" \
  -f location="eastus" \
  -f deploy_demo_vms=true
```

### Local Bicep Deployment

```bash
# Validate
az bicep build --file infra/main.bicep

# What-if (preview changes)
az deployment sub what-if \
  --template-file infra/main.bicep \
  --location eastus \
  --parameters \
    environment=demo \
    location=eastus \
    deployDemoVMs=true \
    sshPublicKey="$(cat ~/.ssh/id_rsa.pub)"

# Deploy
az deployment sub create \
  --template-file infra/main.bicep \
  --location eastus \
  --parameters \
    environment=demo \
    location=eastus \
    deployDemoVMs=true \
    sshPublicKey="$(cat ~/.ssh/id_rsa.pub)"
```

## Architecture

### Resources Created

```
Resource Group (cis-cis-{env}-rg)
├── Storage Account (cis evidence + reports)
│   ├── Blob Containers
│   │   ├── cis-evidence (audit results)
│   │   ├── cis-reports (HTML, JSON, SARIF)
│   │   └── cis-inventory (discovered resources)
│   └── File Share (ansible cache)
│
├── Key Vault (cis-{env}-kv)
│   └── Secrets
│       ├── audit-ssh-key (for VM access)
│       └── audit-token (if needed)
│
├── Virtual Network (cis-{env}-vnet)
│   ├── Subnet (10.0.1.0/24)
│   └── NSG
│       ├── Allow SSH (port 22)
│       ├── Allow RDP (port 3389)
│       └── Allow all outbound (for package updates)
│
├── Log Analytics Workspace (cis-{env}-law)
│   └── Retention: 30 days
│
├── Application Insights (cis-{env}-ai)
│   └── Connected to Log Analytics
│
└── Virtual Machines (demo)
    ├── cis-linux-0 (Ubuntu 22.04)
    ├── cis-linux-1 (RHEL 9)
    ├── cis-windows-0 (Windows Server 2022)
    └── cis-windows-1 (Windows Server 2022)
```

## Parameters

### main.bicep

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `environment` | string | `demo` | Environment name (dev, test, prod, demo) |
| `location` | string | `eastus` | Azure region |
| `namePrefix` | string | `cis` | Resource naming prefix |
| `adminUsername` | string | `azureuser` | VM admin user |
| `sshPublicKey` | string | `""` | SSH public key for VMs |
| `deployDemoVMs` | bool | `true` | Create demo VMs? |
| `demoVMCount` | int | `2` | Number of demo VMs |

### Typical Invocations

```bicep
// Demo (create everything)
az deployment sub create \
  --template-file infra/main.bicep \
  --parameters \
    environment=demo \
    deployDemoVMs=true \
    demoVMCount=2

// Production (no demo VMs)
az deployment sub create \
  --template-file infra/main.bicep \
  --parameters \
    environment=prod \
    deployDemoVMs=false
```

## Outputs

After deployment, retrieve values:

```bash
# Get outputs from latest deployment
az deployment sub show \
  --name cis-deploy-* \
  --query properties.outputs \
  -o json

# Or query resources directly
az storage account list --query "[?contains(name, 'cis')].{name:name, id:id}"
az keyvault list --query "[?contains(name, 'cis')].{name:name, id:id}"
```

## Customization

### Add More VMs

Edit `modules/demo-vms.bicep`:

```bicep
param demoVMCount int = 4  // Change to 4

// Or add specific profiles:
// Linux: i % 3 == 0
// Windows: i % 3 == 1
// Others: i % 3 == 2
```

### Change VM Size

```bicep
vmSize: 'Standard_D2s_v3'  // More powerful
// or
vmSize: 'Standard_B1s'      // Cheaper (not recommended for testing)
```

### Add More Storage Containers

```bicep
resource customContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = {
  parent: blobService
  name: 'my-container'
  properties: {
    publicAccess: 'None'
  }
}
```

### Change Network Range

```bicep
addressPrefix: '10.0.0.0/16'  // Main VNet range
addressPrefix: '10.0.1.0/24'  // Subnet range

// Change to match your infrastructure:
addressPrefix: '172.16.0.0/16'
addressPrefix: '172.16.1.0/24'
```

## Cost Estimation

### Per Month (Demo)

| Resource | Quantity | SKU | Cost |
| --- | --- | --- | --- |
| Virtual Machines | 2 | Standard_B2s | ~$30 |
| Storage Account | 1 | Standard LRS | ~$0.50 |
| Key Vault | 1 | Standard | ~$0.60 |
| Log Analytics | 1 | Pay-as-you-go | ~$2–$5 |
| **Total** | | | **~$33–$36** |

**Note:** Charges accumulate daily. Delete unused resources to avoid ongoing costs.

### Cost Optimization

- Use `Standard_B1s` VMs for testing (but slower)
- Enable auto-shutdown on VMs
- Delete after demo: `az group delete --name cis-cis-demo-rg`

## Troubleshooting

### Storage Account Name Conflict

Storage account names are globally unique. The template uses `${uniqueString(resourceGroup().id)}` to avoid conflicts.

If you get "name already taken":
- Use a different environment name
- Delete the old resource group

### SSH Key Missing

If you didn't provide `sshPublicKey`, VMs will be created but SSH won't work:

```bash
# Add SSH key after creation
az vm user update --resource-group cis-cis-demo-rg \
  --name cis-linux-0 \
  --username azureuser \
  --ssh-key-value "$(cat ~/.ssh/id_rsa.pub)"
```

### Network Connectivity Issues

Verify NSG allows traffic:

```bash
az network nsg rule list \
  --resource-group cis-cis-demo-rg \
  --nsg-name cis-cis-nsg \
  -o table
```

## References

- [Bicep Documentation](https://docs.microsoft.com/en-us/azure/azure-resource-manager/bicep/)
- [Azure Resource Manager Best Practices](https://docs.microsoft.com/en-us/azure/azure-resource-manager/management/best-practices)
- [CIS Azure Foundations Benchmark](https://www.cisecurity.org/benchmark/azure/)
