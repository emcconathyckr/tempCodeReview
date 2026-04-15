# Environment-specific variables for dev

environment = "dev"
region      = "us-east-2"
account_id  = 853641056903
company     = "CKE"
team        = "integrations"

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
