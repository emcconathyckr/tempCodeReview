# ------------------------------------------------------------
# Project: AWS-Punchh
# Loyalty program integration
# ------------------------------------------------------------

module "common" {
  source = "../../modules/common"

  company      = var.company
  team         = var.team
  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}

# ------------------------------------------------------------
# Lambda Function 
# ------------------------------------------------------------
module "lambda" {
  source = "../../modules/lambda"

  name_suffix                         = "lambda-authorizer"
  description                         = "Lambda Authorizer"
  handler                             = "src.lambda_authorizer.lambda_handler"
  runtime                             = "python3.11"
  memory_size                         = var.lambda_memory_size
  role_arn                            = local.cross_account_role_arn
  timeout                             = 900
  lambda_source_repo                  = var.lambda_source_repo
  lambda_source_code_branch           = var.lambda_source_code_branch
  lambda_source_code_path             = "src/lambda"
  lambda_requirments_source_code_path = "src/lambda/src"
  deployment_type                     = "zip"
  skip_lambda_archive_build           = var.skip_lambda_archive_build
  common                              = module.common

  github_token = module.aws_punchh_shared_secrets.secret_json["${var.environment}.github.GITHUB_OAUTH_TOKEN"]

  source_dir = "${path.root}/src/lambda/"

  environment_variables = {
    LOGLEVEL            = "INFO"
    DEPLOY_ENV          = var.environment
    ETL_DYNAMODB_TABLE  = "${module.common.project_service}-pipeline-jobstatus"
    ETL_FIREHOSE_STREAM = "${module.common.project_service}-streamloaddata"
    PROJECT_NAME        = var.project_name
    SECRETNAME_SHARED   = "${var.company}/${var.team}/pipeline/shared/config"
    SECRETNAME_UNIQUE   = "${var.company}/${var.team}/pipeline/unique/${var.project_name}/config"
  }
}

# ------------------------------------------------------------
# Rest API
# ------------------------------------------------------------
resource "aws_api_gateway_rest_api" "this" {
  name = "${var.environment}-${var.company}-${var.project_name}"
  tags = module.common.standard_tags
}

# ------------------------------------------------------------
# Resource Event
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "event" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_rest_api.this.root_resource_id
  path_part   = "event"
}

# ------------------------------------------------------------
# POST Method for /event
# ------------------------------------------------------------
resource "aws_api_gateway_method" "punchh_event_post" {
  rest_api_id      = aws_api_gateway_rest_api.this.id
  resource_id      = aws_api_gateway_resource.event.id
  http_method      = "POST"
  authorization    = "CUSTOM"
  authorizer_id    = aws_api_gateway_authorizer.lambda_authorizer.id
  api_key_required = false
}

# ------------------------------------------------------------
# Integration for /event method
# ------------------------------------------------------------
resource "aws_api_gateway_integration" "punchh_event_post" {
  rest_api_id             = aws_api_gateway_rest_api.this.id
  resource_id             = aws_api_gateway_resource.event.id
  http_method             = aws_api_gateway_method.punchh_event_post.http_method
  integration_http_method = "POST"
  type                    = "AWS"
  uri                     = "arn:aws:apigateway:${var.region}:events:action/PutEvents"
  credentials             = local.cross_account_role_arn
  passthrough_behavior    = "WHEN_NO_TEMPLATES"
  content_handling        = "CONVERT_TO_TEXT"

  request_parameters = {
    "integration.request.header.Content-Type" = "'application/x-amz-json-1.1'"
    "integration.request.header.X-Amz-Target" = "'AWSEvents.PutEvents'"
  }

  request_templates = {
    "application/json" = <<EOF
#set($inputRoot = $input.path('$'))
#set($detail = $util.escapeJavaScript($input.json('$[0]')))
#set($eventName = $input.path('$.event_name'))
#if($inputRoot.toString().substring(0, 1).contains("["))
{
  "Entries": [
    {
      "Source": "api.punchh",
      "DetailType": "$util.escapeJavaScript($eventName)",
      "Detail": "$detail",
      "EventBusName": "${var.eventbridge_bus_name}"
    }
  ]
}
#end
#if(!$inputRoot.toString().substring(0, 1).contains("["))
{
  "Entries": [
    {
      "Source": "api.punchh",
      "DetailType": "$util.escapeJavaScript($eventName)",
      "Detail": "$util.escapeJavaScript($input.json('$').replaceAll("'",""))",
      "EventBusName": "${var.eventbridge_bus_name}"
    }
  ]
}
#end
    EOF
  }
}

# ------------------------------------------------------------
# Method Response for 200 /event
# ------------------------------------------------------------
resource "aws_api_gateway_method_response" "post_200" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.punchh_event_post.http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = false
  }

  response_models = {
    "application/json" = "Empty"
  }
}

# ------------------------------------------------------------
# Method response for 400 /event
# ------------------------------------------------------------
resource "aws_api_gateway_method_response" "post_400" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.punchh_event_post.http_method
  status_code = "400"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = false
  }

  response_models = {
    "application/json" = "Empty"
  }
}

# ------------------------------------------------------------
# Integration response for 200 /event
# ------------------------------------------------------------
resource "aws_api_gateway_integration_response" "post_200_integration" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.punchh_event_post.http_method
  status_code = aws_api_gateway_method_response.post_200.status_code

  depends_on = [
    aws_api_gateway_rest_api.this,
    aws_api_gateway_resource.event,
    aws_api_gateway_method.punchh_event_post,
    aws_api_gateway_method_response.post_200
  ]

  response_templates = {
    "application/json" = jsonencode({ "message" : "Event submitted to EventBridge" })
  }
}

# ------------------------------------------------------------
# APIGW Method GET
# ------------------------------------------------------------
resource "aws_api_gateway_method" "event_get_method" {
  rest_api_id      = aws_api_gateway_rest_api.this.id
  resource_id      = aws_api_gateway_resource.event.id
  http_method      = "GET"
  authorization    = "NONE"
  api_key_required = false

  request_parameters = {
    "method.request.querystring.jobId"     = true
    "method.request.querystring.eventType" = true
  }
}

# ------------------------------------------------------------
# APIGW GET Method integration
# ------------------------------------------------------------
resource "aws_api_gateway_integration" "event_get_int" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.event_get_method.http_method

  integration_http_method = "POST"
  type                    = "AWS"
  credentials             = local.cross_account_role_arn

  uri = "arn:aws:apigateway:${var.region}:events:action/PutEvents"

  passthrough_behavior = "WHEN_NO_TEMPLATES"
  content_handling     = "CONVERT_TO_TEXT"

  request_templates = {
    "application/json" = <<EOF
#set($inputRoot = $input.path('$'))
#set($detail = $util.escapeJavaScript($input.json('$[0]')))
#set($eventName = $input.path('$.event_name'))
#if($inputRoot.toString().substring(0, 1).contains("["))
{
  "Entries": [
    {
      "Source": "api.punchh",
      "DetailType": "$util.escapeJavaScript($eventName)",
      "Detail": "$detail",
      "EventBusName": "${var.eventbridge_bus_name}"
    }
  ]
}
#end
#if(!$inputRoot.toString().substring(0, 1).contains("["))
{
  "Entries": [
    {
      "Source": "api.punchh",
      "DetailType": "$util.escapeJavaScript($eventName)",
      "Detail": "$util.escapeJavaScript($input.json('$').replaceAll("'",""))",
      "EventBusName": "${var.eventbridge_bus_name}"
    }
  ]
}
#end
EOF
  }
}

# ------------------------------------------------------------
# APIGW GET integration response 200 
# ------------------------------------------------------------
resource "aws_api_gateway_integration_response" "event_get_int_200" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.event_get_method.http_method
  status_code = "200"

  depends_on = [
    aws_api_gateway_integration.event_get_int
  ]

  response_templates = {
    "application/json" = jsonencode({
      message = "Event submitted to EventBridge"
    })
  }
}

# ------------------------------------------------------------
# APIGW GET method response 200 
# ------------------------------------------------------------
resource "aws_api_gateway_method_response" "event_get_method_200" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.event_get_method.http_method
  status_code = "200"

  response_models = {
    "application/json" = "Empty"
  }

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = true
  }
}

# ------------------------------------------------------------
# APIGW GET method response 400 
# ------------------------------------------------------------
resource "aws_api_gateway_method_response" "event_get_method_400" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.event.id
  http_method = aws_api_gateway_method.event_get_method.http_method
  status_code = "400"

  response_models = {
    "application/json" = "Empty"
  }

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = true
  }
}

# ------------------------------------------------------------
# APIGW Deployment 
# ------------------------------------------------------------
resource "aws_api_gateway_deployment" "deploy" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  description = "CICD Terraform Deployment"

  depends_on = [
    aws_api_gateway_method.event_get_method,
    aws_api_gateway_integration.event_get_int,
    aws_api_gateway_method.punchh_event_post,
    aws_api_gateway_integration.punchh_event_post
  ]
}

# ------------------------------------------------------------
# APIGW Stage
# ------------------------------------------------------------
resource "aws_api_gateway_stage" "stage" {
  stage_name    = var.environment
  rest_api_id   = aws_api_gateway_rest_api.this.id
  deployment_id = aws_api_gateway_deployment.deploy.id
  description   = "${var.environment} Stage"
  tags = merge(module.common.standard_tags, {
    Function     = "Stage"
    Project      = var.project_name
    ResourceType = "API gateway Stage"
  })
}

# ------------------------------------------------------------
# APIGW Log Group
# ------------------------------------------------------------
resource "aws_cloudwatch_log_group" "api_logs" {
  name              = "API-Gateway-Execution-Logs_${aws_api_gateway_rest_api.this.id}/${var.environment}"
  retention_in_days = 0
}

# ------------------------------------------------------------
# APIGW Method Settings
# ------------------------------------------------------------
resource "aws_api_gateway_method_settings" "all" {
  rest_api_id = aws_api_gateway_rest_api.this.id
  stage_name  = aws_api_gateway_stage.stage.stage_name
  method_path = "*/*" # wildcard for all resources and all methods

  settings {
    metrics_enabled        = var.metrics_enabled
    logging_level          = var.log_level
    data_trace_enabled     = var.data_trace_enabled
    throttling_burst_limit = var.throttling_burst_limit
    throttling_rate_limit  = var.throttling_rate_limit
  }
}

# ------------------------------------------------------------
# APIGW Authorizer
# ------------------------------------------------------------
resource "aws_api_gateway_authorizer" "lambda_authorizer" {
  name                             = var.apigw_lambda_auth_name
  rest_api_id                      = aws_api_gateway_rest_api.this.id
  type                             = var.apigw_lambda_auth_type
  identity_source                  = var.apigw_lambda_auth_identity_source
  authorizer_uri                   = "arn:aws:apigateway:${var.region}:lambda:path/2015-03-31/functions/${module.lambda.lambda_arn}/invocations"
  authorizer_result_ttl_in_seconds = var.apigw_lambda_authorizer_result_ttl_in_seconds
}

# ------------------------------------------------------------
# Lambda Permission
# ------------------------------------------------------------
resource "aws_lambda_permission" "punchh_lambda_invoke" {
  statement_id  = var.lambda_permission_statement_id
  action        = "lambda:InvokeFunction"
  function_name = module.lambda.lambda_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "arn:aws:execute-api:${var.region}:${var.account_id}:${aws_api_gateway_rest_api.this.id}/*"
}

# ------------------------------------------------------------
# Eventbridge Bus + Rule
# ------------------------------------------------------------
module "eventbridge" {
  source               = "../../modules/eventbridge"
  event_bus_name       = var.eventbridge_bus_name
  event_bus_rule_name  = var.eventbridge_rule_name
  event_rule_source    = "api.punchh"
  project_name         = var.project_name
  environment          = var.environment
  tags                 = module.common.standard_tags
  firehose_role_arn    = local.cross_account_role_arn
  delivery_stream_arn  = module.firehose_delivery_stream.delivery_stream_arn
  event_rule_target_id = var.event_rule_target_id
}

# ------------------------------------------------------------
# Firehose DeliveryStream
# ------------------------------------------------------------
module "firehose_delivery_stream" {
  source = "../../modules/firehose"

  delivery_stream_name = "${module.common.project_service}-streamloaddata"

  log_group_name             = "/aws/kinesisfirehose/${module.common.project_service}-streamloaddata"
  log_retention_days         = 7
  cloudwatch_logging_enabled = true

  snowflake_account_url         = module.aws_punchh_shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_ACCOUNT_URL"]
  snowflake_user                = module.aws_punchh_shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_USERNAME"]
  snowflake_private_key         = module.aws_punchh_shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_PRIVATE_KEY"]
  snowflake_key_passphrase      = module.aws_punchh_shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_PRIVATE_PHRASE"]
  snowflake_database            = module.aws_punchh_shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_DATABASE"]
  snowflake_schema              = module.aws_punchh_unique_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_SCHEMA"]
  snowflake_table               = module.aws_punchh_unique_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_TABLE"]
  snowflake_role                = module.aws_punchh_shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_ROLE"]
  content_column_name           = var.firehose_content_column_name
  meta_data_column_name         = var.firehose_meta_data_column_name
  data_loading_option           = var.firehose_data_loading_option
  s3_backup_mode                = var.firehose_s3_backup_mode
  snowflake_role_config_enabled = var.firehose_snowflake_role_config_enabled
  snowflake_buffering_interval  = var.firehose_snowflake_buffering_interval
  snowflake_buffering_size      = var.firhose_snowflake_buffering_size
  snowflake_role_enabled        = var.firehose_snowflake_role_enabled
  retry_duration_seconds        = var.firehose_retry_duration_seconds
  role_arn                      = local.cross_account_role_arn

  s3_buffering_size     = 1
  s3_buffering_interval = 60
  s3_compression_format = "GZIP"
  firehose_s3_bucket    = lower("${var.company}-${var.team}-${var.environment}-${var.project_name}-firehose")

  project_name = var.project_name
  environment  = var.environment
  tags         = module.common.standard_tags
}

# ------------------------------------------------------------
# DynamoDB Status Table
# ------------------------------------------------------------
module "dynamodb" {
  source = "../../modules/dynamodb"

  name_suffix = "jobstatus"
  hash_key    = "jobId"
  common      = module.common
}

# ------------------------------------------------------------
# Secrets Manager Module Unique
# ------------------------------------------------------------
module "aws_punchh_unique_secrets" {
  source      = "../../modules/secretsmanager"
  secret_name = "${var.company}/${var.team}/pipeline/unique/${var.project_name}/config"
}

# ------------------------------------------------------------
# Secrets Manager Module Shared
# ------------------------------------------------------------
module "aws_punchh_shared_secrets" {
  source      = "../../modules/secretsmanager"
  secret_name = "${var.company}/${var.team}/pipeline/shared/flatconfig"
}

# ------------------------------------------------------------
# Local Variables
# ------------------------------------------------------------
locals {
  cross_account_role_arn = "arn:aws:iam::${var.account_id}:role/${module.aws_punchh_shared_secrets.secret_json["${var.environment}.crossroleaccount.NAME"]}"
}