# Global variables
variable "company" {
  type = string
}

variable "team" {
  type = string
}

variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

variable "aws_region" {
  description = "AWS region"
  type        = string
}

# ECS Task Configuration
variable "task_cpu" {
  description = "CPU units for the ECS task"
  type        = number
  default     = 256
}

variable "task_memory" {
  description = "Memory (MiB) for the ECS task"
  type        = number
  default     = 512
}

variable "ecr_image_uri" {
  description = "ECR image URI for the Emplifi extract job"
  type        = string
}

# Network Configuration
variable "vpc_id" {
  description = "VPC ID for ECS task"
  type        = string
}

variable "private_subnet_ids" {
  description = "Private subnet IDs for ECS task"
  type        = list(string)
}

# Terraform State Configuration
variable "terraform_state_bucket" {
  description = "S3 bucket for Terraform state"
  type        = string
}

# Snowflake Configuration
variable "snowflake_account_url" {
  description = "Snowflake account URL"
  type        = string
}

variable "snowflake_user" {
  description = "Snowflake username"
  type        = string
}

variable "snowflake_private_key" {
  description = "Snowflake private key"
  type        = string
  sensitive   = true
}

variable "snowflake_key_passphrase" {
  description = "Snowflake private key passphrase"
  type        = string
  sensitive   = true
}

variable "snowflake_database" {
  description = "Snowflake database name"
  type        = string
}

variable "snowflake_schema" {
  description = "Snowflake schema name"
  type        = string
}

variable "snowflake_table" {
  description = "Snowflake table name"
  type        = string
}

variable "snowflake_role" {
  description = "Snowflake role"
  type        = string
}

# Firehose Configuration
variable "firehose_content_column_name" {
  description = "Content column name for Firehose"
  type        = string
  default     = "SOURCE_JSON"
}

variable "firehose_meta_data_column_name" {
  description = "Metadata column name for Firehose"
  type        = string
  default     = "METADATA_JSON"
}

variable "firehose_data_loading_option" {
  description = "Data loading option for Firehose"
  type        = string
  default     = "VARIANT_CONTENT_AND_METADATA_MAPPING"
}

variable "firehose_s3_backup_mode" {
  description = "S3 backup mode for Firehose"
  type        = string
  default     = "FailedDataOnly"
}

variable "firehose_snowflake_buffering_interval" {
  description = "Snowflake buffering interval in seconds"
  type        = number
  default     = 0
}

variable "firehose_snowflake_buffering_size" {
  description = "Snowflake buffering size in MB"
  type        = number
  default     = 128
}

variable "firehose_retry_duration_seconds" {
  description = "Retry duration in seconds for Firehose"
  type        = number
  default     = 3
}
