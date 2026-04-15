# Naming Module - Generates consistent resource names
# Pattern: {company}-{team}-{project_name}-{suffix}

locals {
  # Core prefix: {company}-{team}-{project_name}
  prefix = "${var.company}-${var.team}-${var.project_name}"

  # Full prefix with environment
  prefix_env = "${var.company}-${var.team}-${var.environment}-${var.project_name}"

  # Company-team prefix (for IAM roles, etc.)
  company_team = "${var.company}-${var.team}"
}

# Resource name outputs following naming convention
output "name" {
  description = "Full resource name: {company}-{team}-{project_name}-{suffix}"
  value       = "${local.prefix}-${var.suffix}"
}

output "name_with_env" {
  description = "Resource name with environment: {company}-{team}-{env}-{project_name}-{suffix}"
  value       = "${local.prefix_env}-${var.suffix}"
}

output "prefix" {
  description = "Project prefix without suffix: {company}-{team}-{project_name}"
  value       = local.prefix
}

output "prefix_with_env" {
  description = "Project prefix with environment: {company}-{team}-{env}-{project_name}"
  value       = local.prefix_env
}

output "company_team" {
  description = "Company-team prefix: {company}-{team}"
  value       = local.company_team
}

# DynamoDB table name with pipeline prefix
output "dynamodb_table" {
  description = "DynamoDB table name: {company}-{team}-{project_name}-pipeline-{suffix}"
  value       = "${local.prefix}-pipeline-${var.suffix}"
}

# Firehose stream name
output "firehose_stream" {
  description = "Firehose stream name: {company}-{team}-{project_name}-{suffix}"
  value       = "${local.prefix}-${var.suffix}"
}

# EventBridge bus name
output "eventbridge_bus" {
  description = "EventBridge bus name: {company}-{team}-{project_name}-{suffix}"
  value       = "${local.prefix}-${var.suffix}"
}

# ECS cluster name
output "ecs_cluster" {
  description = "ECS cluster name: {company}-{team}-{project_name}-{suffix}"
  value       = "${local.prefix}-${var.suffix}"
}

# API Gateway name (includes environment)
output "api_gateway" {
  description = "API Gateway name: {env}-{company}-{project_name}"
  value       = "${var.environment}-${var.company}-${var.project_name}"
}

# Lambda function name
output "lambda_function" {
  description = "Lambda function name: {company}-{team}-{project_name}-{suffix}"
  value       = "${local.prefix}-${var.suffix}"
}

# IAM role name (uses company-team pattern)
output "iam_role" {
  description = "IAM role name: {company}-{team}-{suffix}"
  value       = "${local.company_team}-${var.suffix}"
}

# CloudWatch log group name
output "log_group" {
  description = "CloudWatch log group name: /aws/{service}/{company}-{team}-{project_name}-{suffix}"
  value       = "/aws/${var.suffix}/${local.prefix}"
}

# S3 bucket name (lowercase, with environment)
output "s3_bucket" {
  description = "S3 bucket name: {company}-{team}-{env}-{project_name}-{suffix}"
  value       = lower("${var.company}-${var.team}-${var.environment}-${var.project_name}-${var.suffix}")
}