variable "delivery_stream_name" { type = string }

variable "snowflake_account_url" { type = string }
variable "snowflake_database" { type = string }
variable "snowflake_private_key" { type = string }
variable "snowflake_schema" { type = string }
variable "snowflake_role_enabled" { type = bool }
variable "snowflake_role" { type = string }
variable "snowflake_table" { type = string }
variable "snowflake_user" { type = string }
variable "snowflake_key_passphrase" { type = string }

variable "snowflake_role_config_enabled" {
  type = bool
}

variable "log_group_name" {
  type = string
}

variable "log_retention_days" {
  type = string
}

variable "content_column_name" { type = string }
variable "data_loading_option" { type = string }
variable "meta_data_column_name" { type = string }

variable "retry_duration_seconds" { type = number }

variable "role_arn" { type = string }

variable "s3_backup_mode" { type = string }
variable "firehose_s3_bucket" { type = string }

variable "s3_compression_format" { type = string }

variable "tags" {
  type = map(string)
}

variable "snowflake_buffering_interval" {
  type = number
}

variable "snowflake_buffering_size" {
  type = number
}

variable "s3_buffering_interval" {
  type = number
}

variable "s3_buffering_size" {
  type = number
}

variable "cloudwatch_logging_enabled" {
  type = bool
}

variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}