variable "project_name" {
  type = string
}

variable "enable_default_methods" {
  type    = bool
  default = true
}

variable "post_run_integration_uri" {
  type    = string
  default = null
}

variable "dynamodb_table_name" {
  description = "Name of the DynamoDB table to query for job status (used in the direct DynamoDB Query integration)"
  type        = string
  default     = null
}

variable "stage_name" {
  type = string
}

variable "eventbridge_bus_name" {
  description = "EventBridge bus name for POST integration"
  type        = string
  default     = null
}

variable "use_eventbridge_integration" {
  description = "Use EventBridge integration for POST method instead of Lambda"
  type        = bool
  default     = false
}

variable "apigw_eventbridge_role_arn" {
  description = "IAM role ARN that API Gateway assumes to call EventBridge PutEvents. Required when use_eventbridge_integration = true."
  type        = string
  default     = null
}

variable "environment" {
  description = "Deployment environment (dev, test, prod). Used for custom domain naming."
  type        = string
  default     = null
}

variable "route53_hosted_zone_id" {
  type    = string
  default = null
}

variable "route_53_dns_name" {
  type    = string
  default = null
}

variable "route_53_type" {
  type    = string
  default = null
}

variable "apigw_base_path" {
  type    = string
  default = null
}

variable "api_custom_domain_name" {
  type    = string
  default = null
}

variable "acm_certificate_arn" {
  type    = string
  default = null
}

variable "include_custom_domain" {
  type    = bool
  default = false
}

variable "include_usage_plan_api_key" {
  type    = bool
  default = true
}

variable "apigw_authorizer_uri" {
  type    = string
  default = null
}

variable "include_apigw_authorizer" {
  type    = bool
  default = false
}

variable "tags" {
  type = map(string)
}

variable "job_api_key_value" {
  type    = string
  default = null
}
