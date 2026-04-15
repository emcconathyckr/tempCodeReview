# ------------------------------------------------------------
# Firehose Module
#
# This module provisions a fully configured Kinesis Firehose delivery
# stream for sending data to Snowflake, along with its required S3 bucket
# and CloudWatch log group.
#
# Resources included:
#     - Firehose S3 Bucket
#     - Firehose Delivery Stream with Snowflake configuration
#     - CloudWatch Log Group for Firehose
#
# Features:
#     - Snowflake buffering and role configuration
#     - Optional CloudWatch logging for monitoring
#     - S3 backup for failed records
#     - Configurable data loading options and retry behavior
#
# Tags are applied consistently for Project, Function, ResourceType, and STAGE
#
# Usage:
#     - Specify delivery stream, S3 bucket, and Snowflake configuration in
#       the module variables
#     - CloudWatch logging and S3 backup are configurable through variables
#
# Notes:
#     - Firehose automatically uses the provided role ARN for both S3 and Snowflake
#     - Metadata and content column mapping is configurable
#     - Snowflake role configuration can be enabled or disabled
# ------------------------------------------------------------

resource "aws_kinesis_firehose_delivery_stream" "firehose_to_snowflake" {
  name        = var.delivery_stream_name
  destination = "snowflake"

  snowflake_configuration {
    account_url          = var.snowflake_account_url
    buffering_size       = var.snowflake_buffering_size
    buffering_interval   = var.snowflake_buffering_interval
    database             = var.snowflake_database
    private_key          = var.snowflake_private_key
    schema               = var.snowflake_schema
    table                = var.snowflake_table
    user                 = var.snowflake_user
    key_passphrase       = var.snowflake_key_passphrase
    content_column_name  = var.content_column_name
    metadata_column_name = var.meta_data_column_name
    data_loading_option  = var.data_loading_option
    retry_duration       = var.retry_duration_seconds
    s3_backup_mode       = var.s3_backup_mode
    role_arn             = var.role_arn
    snowflake_role_configuration {
      enabled        = var.snowflake_role_config_enabled
      snowflake_role = var.snowflake_role
    }

    cloudwatch_logging_options {
      enabled         = var.cloudwatch_logging_enabled
      log_group_name  = var.log_group_name
      log_stream_name = "SnowflakeStreamloaddata${var.project_name}"
    }

    s3_configuration {
      role_arn           = var.role_arn
      bucket_arn         = aws_s3_bucket.bucket.arn
      buffering_size     = var.s3_buffering_size
      buffering_interval = var.s3_buffering_interval
      compression_format = var.s3_compression_format
    }
  }

  tags = merge(var.tags, {
    Function     = "FirehoseDeliveryStream"
    Project      = "${var.project_name}"
    ResourceType = "Firehose Delivery Stream"
    STAGE        = var.environment
  })

}

resource "aws_s3_bucket" "bucket" {
  bucket = var.firehose_s3_bucket
  tags = merge(var.tags, {
    Function     = "Storage"
    ResourceType = "S3Bucket"
    Project      = "${var.project_name}"
    STAGE        = var.environment
  })
}

resource "aws_cloudwatch_log_group" "firehose_log_group" {
  name              = var.log_group_name
  retention_in_days = var.log_retention_days
  tags = merge(var.tags, {
    Function     = "LogGroup"
    ResourceType = "Log Group"
    Project      = "${var.project_name}"
    STAGE        = var.environment
  })
}