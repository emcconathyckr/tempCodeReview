# Environment-specific variables for dev

environment  = "dev"
region       = "us-east-2"
account_id   = 853641056903
company      = "cke"
team         = "integrations"
project_name = "shared"

tags = {
  Owner             = "Corporate Applications"
  ProjectExpiration = "12/31/9999"
  CostCenter        = "Corporate Applications"
  Environment       = "dev"
  SupportPartner    = "AWS"
  Function          = "Compute"
  Team              = "Integrations"
  CreatedBy         = "Integrations-Centralized-Deployments"
}

# API Gateway
apigw_stage_name = "dev"

# DynamoDB
dynamodb_hash_key = "jobId"

# ECS Cluster Networking is sourced from Secrets Manager:
# CKE/integrations/pipeline/shared/flatconfig → dev.networking.VPC_ID / dev.networking.PRIVATE_SUBNET_IDS
