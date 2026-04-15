# Environment-specific variables for prod

environment = "prod"
region      = "us-east-2"
account_id  = 903063718783
company     = "CKE"
team        = "integrations"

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

# Terraform variables (fill in values below)
project_name   = "transunion-customer-data"
s3_bucket_name = "cke-integrations-transunion-customer-data"

lambda_memory_size              = 512
lambda_source_repo              = "AWS-TransUnion-CustomerData"
lambda_source_code_branch       = "main"
skip_lambda_archive_build       = false
destination_s3_reporting_bucket = "ckereportingdata"

iam_storage_integration_sf_role_arn = "arn:aws:iam::708014598823:user/16ty-s-v2sw0819"
iam_storage_integration_external_id = "CKR_SFCRole=2_bZThF6yZge/4/ZVulzPB3+0dMsU="
