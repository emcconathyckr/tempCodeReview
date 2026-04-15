# API Gateway Outputs
output "api_gateway_id" {
  description = "ID of the JAMS API Gateway"
  value       = module.apigateway.rest_api_id
}

output "api_gateway_url" {
  description = "Invoke URL of the JAMS API Gateway"
  value       = "https://${module.apigateway.rest_api_id}.execute-api.${var.aws_region}.amazonaws.com/${var.apigw_stage_name}"
}

# DynamoDB Outputs
output "dynamodb_table_name" {
  description = "Name of the shared DynamoDB job-status table"
  value       = module.dynamodb.table_name
}

output "dynamodb_table_arn" {
  description = "ARN of the shared DynamoDB job-status table"
  value       = module.dynamodb.table_arn
}

# ECS Job Runner Outputs
output "ecs_cluster_id" {
  description = "ID of the ECS job runner cluster"
  value       = module.ecs_job_runner.cluster_id
}

output "ecs_cluster_arn" {
  description = "ARN of the ECS job runner cluster"
  value       = module.ecs_job_runner.cluster_arn
}

output "ecs_cluster_name" {
  description = "Name of the ECS job runner cluster"
  value       = module.ecs_job_runner.cluster_name
}

output "ecs_security_group_id" {
  description = "ID of the ECS tasks security group"
  value       = module.ecs_job_runner.security_group_id
}

output "ecs_execution_role_arn" {
  description = "ARN of the ECS task execution role"
  value       = module.ecs_job_runner.execution_role_arn
}

output "ecs_execution_role_name" {
  description = "Name of the ECS task execution role"
  value       = module.ecs_job_runner.execution_role_name
}

# EventBridge Outputs
output "eventbridge_bus_name" {
  description = "Name of the shared EventBridge job runner bus"
  value       = aws_cloudwatch_event_bus.jobrunner.name
}

output "eventbridge_bus_arn" {
  description = "ARN of the shared EventBridge job runner bus"
  value       = aws_cloudwatch_event_bus.jobrunner.arn
}

# IAM Role Outputs
output "cross_account_role_arn" {
  description = "ARN of the cross-account deployment role used for all service integrations"
  value       = data.aws_iam_role.cross_account.arn
}

# Common Module Outputs
output "project_service" {
  description = "Project service identifier (company-team-project_name)"
  value       = module.common.project_service
}

output "standard_tags" {
  description = "Standard tags applied to all resources"
  value       = module.common.standard_tags
}
