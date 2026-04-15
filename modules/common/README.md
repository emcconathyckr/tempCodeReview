# Common Module

Centralizes shared variables and provides standard tags for all resources.

## Usage

```hcl
module "common" {
  source = "../../modules/common"

  company     = "CKE"
  team        = "integrations"
  project_name = "awspunchh"
  environment  = "dev"
  tags         = var.tags
}

# Access common outputs
module.common.project_service       # CKE-integrations-awspunchh
module.common.standard_tags         # { Environment = "dev", Team = "integrations", ... }
module.common.shared_secret_path    # CKE/integrations/pipeline/shared/flatconfig
module.common.unique_secret_path    # CKE/integrations/pipeline/unique/awspunchh/config
module.common.prefix                # CKE-integrations-awspunchh
module.common.company_team          # CKE-integrations
```

## Variables

| Name         | Description                          | Type        | Required |
| ------------ | ------------------------------------ | ----------- | -------- |
| company      | Company identifier (e.g., CKE)       | string      | Yes      |
| team         | Team identifier (e.g., integrations) | string      | Yes      |
| project_name | Project name (e.g., awspunchh)       | string      | Yes      |
| environment  | Environment (dev, test, prod)        | string      | Yes      |
| tags         | Additional tags to merge             | map(string) | No       |
| aws_region   | AWS region                           | string      | No       |

## Outputs

| Name                   | Description                                                            |
| ---------------------- | ---------------------------------------------------------------------- |
| project_service        | Project service identifier: {company}-{team}-{project_name}            |
| standard_tags          | Standard tags for all resources                                        |
| shared_secret_path     | AWS Secrets Manager path for shared secrets                            |
| unique_secret_path     | AWS Secrets Manager path for project-specific secrets                  |
| cross_account_role_arn | Cross-account IAM role ARN                                             |
| prefix                 | Project prefix: {company}-{team}-{project_name}                        |
| prefix_with_env        | Project prefix with environment: {company}-{team}-{env}-{project_name} |
| company_team           | Company-team prefix: {company}-{team}                                  |

## Standard Tags

The module provides the following standard tags:

- Owner: Corporate Applications
- ProjectExpiration: 12/31/9999
- CostCenter: Corporate Applications
- Environment: (from variable)
- SupportPartner: AWS
- Team: (from variable)
- Project: (from variable)
- Company: (from variable)
- CreatedBy: Integrations-Centralized-Deployments