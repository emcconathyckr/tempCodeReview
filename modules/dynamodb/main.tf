# ------------------------------------------------------------
# DynamoDB Module
#
# This module provisions a fully configured DynamoDB table for project usage.
# It includes table creation, provisioned throughput, TTL configuration, and tagging.
#
# Naming Convention:
#   Uses name_suffix with common module
#   Auto-generates: {company}-{team}-{project_name}-pipeline-{suffix}
#
#   Resources:
#         - DynamoDB Table
#
# By default, the table will be created with PROVISIONED throughput. 
# Projects may modify read_capacity and write_capacity variables to adjust throughput.
#
# TTL (Time to Live) is configurable using the variables "ttl_attribute" and "ttl_enabled".
#
# Tags are automatically added using the provided "common" module and include:
#     - Function = "DynamoDB"
#     - Project  = project_service
#     - STAGE    = environment
#     - ResourceType = "DynamoDB Table"
#
# ------------------------------------------------------------

locals {
  # Generate table name using common module
  table_name = "${var.common.prefix}-pipeline-${var.name_suffix}"
}

resource "aws_dynamodb_table" "this" {
  name         = local.table_name
  billing_mode = "PROVISIONED"

  read_capacity  = var.read_capacity
  write_capacity = var.write_capacity

  hash_key = var.hash_key

  attribute {
    name = var.hash_key
    type = var.hash_key_type
  }

  ttl {
    attribute_name = var.ttl_attribute
    enabled        = var.ttl_enabled
  }

  tags = merge(var.common.standard_tags, {
    Function     = "Storage"
    Project      = var.common.project_service
    STAGE        = var.common.environment
    ResourceType = "DynamoDB"
  })
}