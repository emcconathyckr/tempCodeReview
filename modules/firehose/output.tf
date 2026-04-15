output "bucket_arn" {
  value       = aws_s3_bucket.bucket.arn
  description = "ARN of the Firehose S3 bucket"
}

output "delivery_stream_arn" {
  value       = aws_kinesis_firehose_delivery_stream.firehose_to_snowflake.arn
  description = "ARN of the Firehose delivery stream"
}

output "delivery_stream_name" {
  value       = aws_kinesis_firehose_delivery_stream.firehose_to_snowflake.name
  description = "Name of the Firehose delivery stream"
}

output "log_group_name" {
  value       = aws_cloudwatch_log_group.firehose_log_group.name
  description = "Name of the Firehose log group"
}
