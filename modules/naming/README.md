# Naming Module

Generates consistent resource names following the pattern `{company}-{team}-{project_name}-{suffix}`.

## Usage

```hcl
module "naming" {
  source = "../../modules/naming"
  
  company     = "CKE"
  team        = "integrations"
  project_name = "awspunchh"
  environment  = "dev"
  suffix       = "jobstatus"
}

# Use generated names
module.naming.name                  # CKE-integrations-awspunchh-jobstatus
module.naming.dynamodb_table        # CKE-integrations-awspunchh-pipeline-jobstatus
module.naming.lambda_function       # CKE-integrations-awspunchh-jobstatus
module.naming.iam_role              # CKE-integrations-jobstatus
module.naming.api_gateway           # dev-CKE-awspunchh
```

## Variables

| Name         | Description                          | Type   | Required |
| ------------ | ------------------------------------ | ------ | -------- |
| company      | Company identifier (e.g., CKE)       | string | Yes      |
| team         | Team identifier (e.g., integrations) | string | Yes      |
| project_name | Project name (e.g., awspunchh)       | string | Yes      |
| environment  | Environment (dev, test, prod)        | string | Yes      |
| suffix       | Resource-specific suffix             | string | Yes      |

## Outputs

| Name            | Description                                                                    |
| --------------- | ------------------------------------------------------------------------------ |
| name            | Full resource name: {company}-{team}-{project_name}-{suffix}                   |
| name_with_env   | Resource name with environment: {company}-{team}-{env}-{project_name}-{suffix} |
| prefix          | Project prefix: {company}-{team}-{project_name}                                |
| prefix_with_env | Project prefix with environment                                                |
| company_team    | Company-team prefix: {company}-{team}                                          |
| dynamodb_table  | DynamoDB table name with pipeline prefix                                       |
| firehose_stream | Firehose stream name                                                           |
| eventbridge_bus | EventBridge bus name                                                           |
| ecs_cluster     | ECS cluster name                                                               |
| api_gateway     | API Gateway name                                                               |
| lambda_function | Lambda function name                                                           |
| iam_role        | IAM role name (company-team pattern)                                           |
| log_group       | CloudWatch log group name                                                      |
| s3_bucket       | S3 bucket name (lowercase)                                                     |