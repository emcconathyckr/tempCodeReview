# ------------------------------------------------------------
# EventBridge Module Outputs
# ------------------------------------------------------------

# Event Bus
output "event_bus_name" {
  description = "The name of the CloudWatch Event Bus"
  value       = aws_cloudwatch_event_bus.bus.name
}

output "event_bus_arn" {
  description = "The ARN of the CloudWatch Event Bus"
  value       = aws_cloudwatch_event_bus.bus.arn
}

# Event Rule
output "event_rule_name" {
  description = "The name of the CloudWatch Event Rule"
  value       = aws_cloudwatch_event_rule.rule.name
}

output "event_rule_arn" {
  description = "The ARN of the CloudWatch Event Rule"
  value       = aws_cloudwatch_event_rule.rule.arn
}

# Event Target
output "event_target_id" {
  description = "The target ID associated with the CloudWatch Event Rule"
  value       = aws_cloudwatch_event_target.target.target_id
}

output "event_target_arn" {
  description = "The ARN of the target for the CloudWatch Event Rule"
  value       = aws_cloudwatch_event_target.target.arn
}