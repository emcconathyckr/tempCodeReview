
variable "company" {
  type = string
}

variable "account_id" {
  type = number
}

variable "team" {
  type = string
}

# Environment / Stage
variable "environment" {
  description = "Deployment environment (dev, test, prod)"
  type        = string
}

variable "region" {
  type = string
}

# Project name
variable "project_name" {
  description = "Project name"
  type        = string
  default     = "awspunchh"
}

# API Gateway Custom Domain Name
# variable "api_custom_domain_name" {
#   description = "Custom domain prefix for API Gateway"
#   type        = string
#   default     = "punchh"
# }

# # ACM Certificate ARN for custom domain
# variable "acm_certificate_arn" {
#   description = "ACM certificate ARN for the API Gateway custom domain"
#   type        = string
#   default     = 
# }

# # Route53 Hosted Zone ID
# variable "route53_hosted_zone_id" {
#   description = "Hosted Zone ID for Route53 to create alias record"
#   type        = string
# }

# # Route53 Hosted Zone Name
# variable "route53_hosted_zone_name" {
#   description = "Hosted Zone name (e.g., dev.ckr-api.com.)"
#   type        = string
# }

# Lambda authorizer ID (if using custom auth)
variable "lambda_authorizer_id" {
  description = "Lambda authorizer ID for API Gateway methods"
  type        = string
  default     = ""
}

variable "lambda_source_code_branch" {
  type = string
}

variable "lambda_source_repo" {
  type = string
}

# IAM Role ARN for API Gateway to call EventBridge
# variable "apigw_to_eventbridge_role_arn" {
#   description = "IAM role ARN that API Gateway uses to put events to EventBridge"
#   type        = string
# }

# EventBridge Bus Name
variable "eventbridge_bus_name" {
  description = "EventBridge bus name to send events to"
  type        = string
}

# EventBridge Rule Name
variable "eventbridge_rule_name" {
  description = "EventBridge Rule name"
  type        = string
}

# Optional GET and POST paths for API Gateway (can extend for multiple methods)
# variable "post_path" {
#   description = "POST path for API Gateway resource"
#   type        = string
#   default     = "/jams/run/${var.project_name}"
# }

# variable "get_path" {
#   description = "GET path for API Gateway resource"
#   type        = string
#   default     = "/jams/status/${var.project_name}/{job_id}"
# }

# Logging settings
variable "enable_access_logs" {
  description = "Enable API Gateway access logging"
  type        = bool
}

variable "log_level" {
  description = "Logging level for API Gateway stage (ERROR, INFO)"
  type        = string
}

variable "metrics_enabled" {
  description = "Enable CloudWatch metrics for API Gateway stage"
  type        = bool
}

variable "data_trace_enabled" {
  description = "Enable detailed data tracing for API Gateway stage"
  type        = bool
}

variable "lambda_memory_size" {
  type    = number
  default = 512
}

# variable "cross_account_role_arn" {
#   type = string
# }

variable "tags" {
  type = map(string)
}

variable "project_folder" {
  type = string
}

variable "event_rule_target_id" {
  type = string
}


variable "throttling_burst_limit" {
  type = number
}

variable "throttling_rate_limit" {
  type = number
}

variable "apigw_lambda_auth_name" {
  type = string
}

variable "apigw_lambda_auth_type" {
  type = string
}

variable "apigw_lambda_auth_identity_source" {
  type = string
}

variable "apigw_lambda_authorizer_result_ttl_in_seconds" {
  type = number
}

variable "dynamodb_read_capacity" {
  type = number
}

variable "dynamodb_write_capacity" {
  type = number
}

variable "firehose_retry_duration_seconds" {
  type = number
}

variable "firehose_snowflake_role_enabled" {
  type = bool
}

variable "firhose_snowflake_buffering_size" {
  type = number
}

variable "firehose_snowflake_buffering_interval" {
  type = number
}

variable "firehose_snowflake_role_config_enabled" {
  type = bool
}

variable "firehose_s3_backup_mode" {
  type = string
}

variable "firehose_data_loading_option" {
  type = string
}

variable "firehose_meta_data_column_name" {
  type = string
}

variable "firehose_content_column_name" {
  type = string
}

variable "firehose_role_name" {
  type = string
}

variable "lambda_permission_statement_id" {
  type = string
}

variable "skip_lambda_archive_build" {
  type = bool
}