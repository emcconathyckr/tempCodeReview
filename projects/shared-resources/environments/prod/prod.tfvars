# Environment-specific variables for prod

environment  = "prod"
region       = "us-east-2"
account_id   = 903063718783
company      = "cke"
team         = "integrations"
project_name = "shared"

tags = {
  Owner             = "Corporate Applications"
  ProjectExpiration = "12/31/9999"
  CostCenter        = "Corporate Applications"
  Environment       = "prod"
  SupportPartner    = "AWS"
  Function          = "Compute"
  Team              = "Integrations"
  CreatedBy         = "Integrations-Centralized-Deployments"
}

# API Gateway
apigw_stage_name = "prod"

# DynamoDB
dynamodb_hash_key = "jobId"

# ECS Cluster Networking is sourced from Secrets Manager:
# CKE/integrations/pipeline/shared/flatconfig → prod.networking.VPC_ID / prod.networking.PRIVATE_SUBNET_IDS
