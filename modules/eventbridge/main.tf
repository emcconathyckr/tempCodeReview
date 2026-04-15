# ------------------------------------------------------------
# This module provisions a fully configured EventBridge setup for project usage.
# It includes the creation of an Event Bus, Event Rule, and Event Target.
# Projects may override names, event patterns, target ARNs, and roles as needed.
#
#   Resources:
#         - CloudWatch Event Bus
#         - CloudWatch Event Rule
#         - CloudWatch Event Target
#
# The Event Bus is created using the variable "event_bus_name" and tagged automatically:
#     - Function = "LogGroup"
#     - ResourceType = "Log Group"
#     - Project  = project_name
#     - STAGE    = environment
#
# The Event Rule is configured with:
#     - Name: var.event_bus_rule_name
#     - Event Bus: the above-created Event Bus
#     - Event Pattern: JSON pattern based on "event_rule_source" variable
#
# The Event Target links the rule to a downstream resource (like a Firehose delivery stream)
# using the variables:
#     - delivery_stream_arn: the ARN of the target resource
#     - firehose_role_arn: IAM role allowing EventBridge to put data to the target
#
# The target_id is configurable per project - var.event_rule_target_id
#
# ------------------------------------------------------------

resource "aws_cloudwatch_event_bus" "bus" {
  name = var.event_bus_name
  tags = merge(var.tags, {
    Function     = "EventBus"
    ResourceType = "EventBus"
    Project      = "${var.project_name}"
    STAGE        = var.environment
  })
}

resource "aws_cloudwatch_event_rule" "rule" {
  name           = var.event_bus_rule_name
  event_bus_name = aws_cloudwatch_event_bus.bus.name

  event_pattern = jsonencode({
    source = [var.event_rule_source]
  })
}

resource "aws_cloudwatch_event_target" "target" {
  rule           = aws_cloudwatch_event_rule.rule.name
  event_bus_name = aws_cloudwatch_event_bus.bus.name
  target_id      = var.event_rule_target_id

  arn = var.delivery_stream_arn

  role_arn = var.firehose_role_arn
}