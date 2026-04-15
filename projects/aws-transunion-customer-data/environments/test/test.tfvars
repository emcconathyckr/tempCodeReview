# Environment-specific variables for test

environment = "test"
region      = "us-east-2"
account_id  = 814214226142
company     = "CKE"
team        = "integrations"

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
project_name   = "transunion-customer-data"
s3_bucket_name = "testcke-integrations-transunion-customer-data"

lambda_memory_size              = 512
lambda_source_repo              = "AWS-TransUnion-CustomerData"
lambda_source_code_branch       = "TEST"
skip_lambda_archive_build       = false
destination_s3_reporting_bucket = "testckereportingdata"

iam_storage_integration_sf_role_arn = "arn:aws:iam::708014598823:user/16ty-s-v2sw0819"
iam_storage_integration_external_id = "CKR_SFCRole=2_A+HvHXJQqzd7KS6Z0aJEByZMPd8="
