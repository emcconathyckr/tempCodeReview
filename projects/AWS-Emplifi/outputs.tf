# ECS Task Outputs
output "task_definition_arn" {
  description = "ARN of the Emplifi extract task definition"
  value       = aws_ecs_task_definition.emplifi.arn
}

output "task_definition_family" {
  description = "Family of the Emplifi extract task definition"
  value       = aws_ecs_task_definition.emplifi.family
}

# EventBridge Outputs
output "eventbridge_rule_arn" {
  description = "ARN of the EventBridge rule for Emplifi jobs"
  value       = aws_cloudwatch_event_rule.job_trigger.arn
}

output "firehose_eventbridge_rule_arn" {
  description = "ARN of the EventBridge rule for Firehose"
  value       = aws_cloudwatch_event_rule.firehose_trigger.arn
}

# Firehose Outputs
output "firehose_delivery_stream_arn" {
  description = "ARN of the Firehose delivery stream"
  value       = module.firehose_delivery_stream.delivery_stream_arn
}

output "firehose_delivery_stream_name" {
  description = "Name of the Firehose delivery stream"
  value       = module.firehose_delivery_stream.delivery_stream_name
}

output "firehose_s3_bucket" {
  description = "S3 bucket for Firehose backup"
  value       = module.firehose_delivery_stream.bucket_arn
}

# IAM Role Outputs
output "cross_account_role_arn" {
  description = "ARN of the cross-account deployment role used for all service integrations"
  value       = data.aws_iam_role.cross_account.arn
}
