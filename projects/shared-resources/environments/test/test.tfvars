# Environment-specific variables for test

environment  = "test"
region       = "us-east-2"
account_id   = 814214226142
company      = "cke"
team         = "integrations"
project_name = "shared"

tags = {
  Owner             = "Corporate Applications"
  ProjectExpiration = "12/31/9999"
  CostCenter        = "Corporate Applications"
  Environment       = "test"
  SupportPartner    = "AWS"
  Function          = "Compute"
  Team              = "Integrations"
  CreatedBy         = "Integrations-Centralized-Deployments"
}

# API Gateway
apigw_stage_name = "test"

# DynamoDB
dynamodb_hash_key = "jobId"

# ECS Cluster Networking is sourced from Secrets Manager:
# CKE/integrations/pipeline/shared/flatconfig → test.networking.VPC_ID / test.networking.PRIVATE_SUBNET_IDS
