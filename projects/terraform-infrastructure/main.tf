# ------------------------------------------------------------
# Project: terraform-infrastructure
# Base infrastructure for Terraform state management
# ------------------------------------------------------------

module "common" {
  source = "../../modules/common"

  company      = var.company
  team         = var.team
  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}

locals {
  env_prefix = var.environment == "prod" ? "" : var.environment
}

# ------------------------------------------------------------
# DynamoDB Module for Deployment Tracking
# ------------------------------------------------------------
resource "aws_dynamodb_table" "deployment_table" {
  name         = var.dynamodb_table_name
  billing_mode = "PROVISIONED"

  read_capacity  = var.dynamodb_read_capacity
  write_capacity = var.dynamodb_write_capacity

  hash_key  = var.dynamodb_hash_key
  range_key = "deployed_at"

  attribute {
    name = var.dynamodb_hash_key
    type = var.dynamodb_hash_key_type
  }

  attribute {
    name = "deployed_at"
    type = "S"
  }

  ttl {
    attribute_name = var.dynamodb_ttl_attribute
    enabled        = var.dynamodb_ttl_enabled
  }

  tags = merge(module.common.standard_tags, {
    Function     = "Storage"
    ResourceType = "DynamoDB"
  })
}

# ------------------------------------------------------------
# SSM Parameter Store
# ------------------------------------------------------------
resource "aws_ssm_parameter" "deployment_state" {
  name        = "/deployments/${var.project_name}/${var.environment}"
  description = "Current deployment state for ${var.project_name} in ${var.environment}"

  type = "SecureString"
  value = jsonencode({
    version     = "UNKNOWN"
    status      = "NOT_DEPLOYED"
    deployed_at = null
    pipeline    = null
    commit      = null
  })

  key_id = "alias/aws/ssm"

  overwrite = true

  tags = merge(module.common.standard_tags, {
    Function     = "Storage"
    ResourceType = "Parameter Store"
  })
}

# ------------------------------------------------------------
# S3 bucket for state files
# ------------------------------------------------------------
resource "aws_s3_bucket" "bucket" {
  bucket = "${local.env_prefix}cke-integrations-terraform-state"

  tags = merge(module.common.standard_tags, {
    Function     = "Storage"
    ResourceType = "S3Bucket"
  })
}

# ------------------------------------------------------------
# S3 bucket versioning
# ------------------------------------------------------------
resource "aws_s3_bucket_versioning" "tf_bucket_versioning" {
  bucket = aws_s3_bucket.bucket.id
  versioning_configuration {
    status = "Enabled"
  }
}

# ------------------------------------------------------------
# DynamoDB Terraform Lock
# ------------------------------------------------------------
resource "aws_dynamodb_table" "terraform_locks" {
  name         = "terraform-locks"
  billing_mode = "PAY_PER_REQUEST"

  hash_key = var.dynamodb_hash_key_terraform_lock

  attribute {
    name = var.dynamodb_hash_key_terraform_lock
    type = var.dynamodb_hash_key_type
  }

  tags = merge(module.common.standard_tags, {
    Function     = "Storage"
    ResourceType = "DynamoDB"
  })
}