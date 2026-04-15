# Common Module - Centralizes shared variables and configurations
# Reduces boilerplate across projects

locals {
  # Core identifiers
  project_service = "${var.company}-${var.team}-${var.project_name}"

  # Standard tags applied to all resources
  standard_tags = merge(var.tags, {
    Owner             = "Corporate Applications"
    ProjectExpiration = "12/31/9999"
    CostCenter        = "Corporate Applications"
    Environment       = var.environment
    SupportPartner    = "AWS"
    Team              = var.team
    Project           = var.project_name
    Company           = var.company
    CreatedBy         = "Integrations-Centralized-Deployments"
  })

  # Secret paths following convention
  shared_secret_path = "${var.company}/${var.team}/pipeline/shared/flatconfig"
  unique_secret_path = "${var.company}/${var.team}/pipeline/unique/${var.project_name}/config"

  # Common ARN patterns
  cross_account_role_name = "cross-account-role-serverless-deployment"
}

# Project service identifier: {company}-{team}-{project_name}
output "project_service" {
  description = "Project service identifier: {company}-{team}-{project_name}"
  value       = local.project_service
}

# Standard tags for all resources
output "standard_tags" {
  description = "Standard tags to apply to all resources"
  value       = local.standard_tags
}

# Shared secret path
output "shared_secret_path" {
  description = "AWS Secrets Manager path for shared secrets"
  value       = local.shared_secret_path
}

# Unique secret path
output "unique_secret_path" {
  description = "AWS Secrets Manager path for project-specific secrets"
  value       = local.unique_secret_path
}

# Cross-account role name (look up ARN via data "aws_iam_role" in each project)
output "cross_account_role_name" {
  description = "Name of the cross-account IAM role used for deployments"
  value       = local.cross_account_role_name
}

# Naming module reference for easy name generation
module "naming" {
  source = "../naming"

  company      = var.company
  team         = var.team
  project_name = var.project_name
  environment  = var.environment
  suffix       = "" # Will be overridden per use
}

# Project prefix for manual name construction
output "prefix" {
  description = "Project prefix: {company}-{team}-{project_name}"
  value       = local.project_service
}

# Project prefix with environment
output "prefix_with_env" {
  description = "Project prefix with environment: {company}-{team}-{env}-{project_name}"
  value       = "${var.company}-${var.team}-${var.environment}-${var.project_name}"
}

# Company-team prefix
output "company_team" {
  description = "Company-team prefix: {company}-{team}"
  value       = "${var.company}-${var.team}"
}

# Environment
output "environment" {
  description = "Environment (dev, test, prod)"
  value       = var.environment
}
