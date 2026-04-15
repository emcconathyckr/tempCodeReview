# Environment-specific variables for test

environment               = "test"
region                    = "us-east-2"
account_id                = 814214226142
company                   = "CKE"
team                      = "integrations"
lambda_source_code_branch = "TEST"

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


# Terraform variables (fill in values below)
project_name            = "terraform-infrastructure"
dynamodb_table_name     = "cke-integrations-deployment-history"
dynamodb_hash_key       = "service_env"
dynamodb_hash_key_type  = "S"
dynamodb_range_key      = "deploy_at_timestamp"
dynamodb_read_capacity  = 5
dynamodb_write_capacity = 5
dynamodb_ttl_attribute  = "expires_at"
dynamodb_ttl_enabled    = true


# terrafomr lock dynamodb variables
dynamodb_hash_key_terraform_lock = "LockID"
