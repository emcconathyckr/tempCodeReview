# environment specific variables

# mains
environment               = "dev"
region                    = "us-east-2"
account_id                = 853641056903
company                   = "CKE"
team                      = "integrations"
lambda_source_code_branch = "feature/IN-7957"

tags = {
  Owner             = "Corporate Applications"
  ProjectExpiration = "12/31/9999"
  CostCenter        = "Corporate Applications"
  Environment       = "dev"
  SupportPartner    = "AWS"
  Function          = "Compute"
  Team              = "Integrations"
  CreatedBy         = "Integrations-Centralized-Deployments"
}

#resources
lambda_source_repo    = "AWS-Punchh"
eventbridge_bus_name  = "CKE-integrations-awspunchh-eventbus"
eventbridge_rule_name = "PunchhEventBusRuleRewards"

enable_access_logs   = true
log_level            = "INFO"
metrics_enabled      = true
data_trace_enabled   = true
lambda_memory_size   = 512
project_folder       = "AWS-Punchh"
event_rule_target_id = "TargetFirehosePunchh"

throttling_burst_limit = 5000
throttling_rate_limit  = 10000

apigw_lambda_auth_name                        = "PunchhLambdaAuth"
apigw_lambda_auth_type                        = "TOKEN"
apigw_lambda_auth_identity_source             = "method.request.header.Authorization"
apigw_lambda_authorizer_result_ttl_in_seconds = 300

dynamodb_read_capacity  = 5
dynamodb_write_capacity = 5

firehose_content_column_name           = "SOURCE_JSON"
firehose_meta_data_column_name         = "METADATA_JSON"
firehose_data_loading_option           = "VARIANT_CONTENT_AND_METADATA_MAPPING"
firehose_s3_backup_mode                = "FailedDataOnly"
firehose_snowflake_role_config_enabled = true
firehose_snowflake_buffering_interval  = 0
firhose_snowflake_buffering_size       = 128
firehose_snowflake_role_enabled        = true
firehose_retry_duration_seconds        = 3

firehose_role_name             = "CKE-integrations-awspunchh--FirehoseEventBridgeRole-6bR5o2GDo9G2"
lambda_permission_statement_id = "CKE-integrations-awspunchh-dev-PunchhLambdaInvokePermission-3gAzl7S7LSBu"
skip_lambda_archive_build      = false