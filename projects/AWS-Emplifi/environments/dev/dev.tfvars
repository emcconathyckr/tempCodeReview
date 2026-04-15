# Environment-specific variables for dev

environment               = "dev"
region                    = "us-east-2"
account_id                = 853641056903
company                   = "CKE"
team                      = "integrations"
lambda_source_code_branch = "DEV"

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
project_name                     = "emplifi"
ecr_image_uri                    = "853641056903.dkr.ecr.us-east-2.amazonaws.com/cke-integrations-imagerepo-emplifi:latest-DEV"
apigw_description                = ""
apigw_post_run_integration_uri   = ""
apigw_get_status_integration_uri = ""
apigw_stage_name                 = ""
unique_secret_path               = ""
shared_secret_path               = ""
