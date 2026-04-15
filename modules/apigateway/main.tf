# ------------------------------------------------------------
# This module provisions a fully configured REST API Gateway for Jams triggers.
# It includes the default resources, methods, integrations, deployment, and stage
# needed for a standard Jams API setup. Projects may override or disable specific
# components as needed.
#
#   Resources:
#         - Rest API
#         - Default API Resources for JAMS
#         - Default POST Method
#         - Default POST Method Integration
#         - Default OPTIONS Method 
#         - Default GET Method
#         - Default GET Method Integration
#         - APIGW Deployment
#         - APIGW Stage
#         - Usage plan
#         - Job API Key
#         - Base Path Mapping
#         - Custom Domain
#         - Route 53 record
#
#
# By default, the GET and POST methods and their respective resources and 
# integrations will be created. 
#
#
# TO DISABLE DEFAULT GET AND POST METHOD CREATIONS:
# 
#     - Change the variable "enable_default_methods" to "false" within module reference
#           in the project/{project_name}/main.tf
#
#
# TO CREATE A CUSTOM DOMAIN FOR YOUR APIGW:
#
#     - Change the variable "include_custom_domain" to "true" within module reference
#           in the project/{project_name}/main.tf
#     
#     - Update the required variables for those resources
#
#
# TO NOT INCLUDE A USAGE PLAN AND JOB API KEY
#
#     - Change the variable "include_usage_plan_api_key" to "false" within module reference
#           in the project/{project_name}/main.tf
#
# TO INCLUDE AN APIGW AUTHORIZER:
#
#     - Change the variable "include_apigw_authorizer" to "true" within module reference
#           in the project/{project_name}/main.tf
#
# ------------------------------------------------------------


# ------------------------------------------------------------
# REST API
# ------------------------------------------------------------
resource "aws_api_gateway_rest_api" "this" {
  name        = "${var.project_name}-api"
  description = "API for ${var.project_name}"
}

# ------------------------------------------------------------
# APIGW resource
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "jams" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_rest_api.this.root_resource_id
  path_part   = "jams"
}

# ------------------------------------------------------------
# APIGW resource
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "run" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_resource.jams[count.index].id
  path_part   = "run"
}

# ------------------------------------------------------------
# APIGW resource
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "run_project" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_resource.run[count.index].id
  path_part   = "{project_name}"
}

# ------------------------------------------------------------
# APIGW Post method
# ------------------------------------------------------------
resource "aws_api_gateway_method" "run_post" {
  count         = var.enable_default_methods ? 1 : 0
  rest_api_id   = aws_api_gateway_rest_api.this.id
  resource_id   = aws_api_gateway_resource.run_project[count.index].id
  http_method   = "POST"
  authorization = "NONE"
}

# ------------------------------------------------------------
# APIGW Post Integration
# ------------------------------------------------------------
resource "aws_api_gateway_integration" "run_post_int" {
  count                   = var.enable_default_methods ? 1 : 0
  rest_api_id             = aws_api_gateway_rest_api.this.id
  resource_id             = aws_api_gateway_resource.run_project[count.index].id
  http_method             = aws_api_gateway_method.run_post[count.index].http_method
  type                    = var.use_eventbridge_integration ? "AWS" : "AWS_PROXY"
  uri                     = var.use_eventbridge_integration ? "arn:aws:apigateway:${data.aws_region.current.region}:events:action/PutEvents" : var.post_run_integration_uri
  integration_http_method = "POST"
  credentials             = var.use_eventbridge_integration ? var.apigw_eventbridge_role_arn : null

  request_templates = var.use_eventbridge_integration ? {
    "application/json" = <<-EOT
      {
        "Entries": [
          {
            "Source": "api-gateway-source",
            "DetailType": "ecs-task-trigger",
            "Detail": "$util.escapeJavaScript($input.body)",
            "EventBusName": "${var.eventbridge_bus_name}"
          }
        ]
      }
    EOT
  } : null
}

# ------------------------------------------------------------
# APIGW Post Method Response (for EventBridge)
# ------------------------------------------------------------
resource "aws_api_gateway_method_response" "run_post_200" {
  count       = var.enable_default_methods && var.use_eventbridge_integration ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.run_project[count.index].id
  http_method = aws_api_gateway_method.run_post[count.index].http_method
  status_code = "200"
}

resource "aws_api_gateway_integration_response" "run_post_200" {
  count       = var.enable_default_methods && var.use_eventbridge_integration ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.run_project[count.index].id
  http_method = aws_api_gateway_method.run_post[count.index].http_method
  status_code = aws_api_gateway_method_response.run_post_200[count.index].status_code
}

# ------------------------------------------------------------
# APIGW Options Method
# ------------------------------------------------------------
resource "aws_api_gateway_method" "run_options" {
  count         = var.enable_default_methods ? 1 : 0
  rest_api_id   = aws_api_gateway_rest_api.this.id
  resource_id   = aws_api_gateway_resource.run_project[count.index].id
  http_method   = "OPTIONS"
  authorization = "NONE"
}

# ------------------------------------------------------------
# APIGW Options Integration
# ------------------------------------------------------------
resource "aws_api_gateway_integration" "run_options_int" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.run_project[count.index].id
  http_method = aws_api_gateway_method.run_options[count.index].http_method
  type        = "MOCK"

  request_templates = {
    "application/json" = "{\"statusCode\": 200}"
  }
}

# ------------------------------------------------------------
# /jams/status/{project_name}/{job_id}
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "status" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_resource.jams[count.index].id
  path_part   = "status"
}

# ------------------------------------------------------------
# APIGW Resource
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "status_project" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_resource.status[count.index].id
  path_part   = var.project_name
}

# ------------------------------------------------------------
# APIGW Resource
# ------------------------------------------------------------
resource "aws_api_gateway_resource" "job_id" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  parent_id   = aws_api_gateway_resource.status_project[count.index].id
  path_part   = "{job_id}"
}

# ------------------------------------------------------------
# APIGW GET method
# ------------------------------------------------------------
resource "aws_api_gateway_method" "status_get_method" {
  count            = var.enable_default_methods ? 1 : 0
  rest_api_id      = aws_api_gateway_rest_api.this.id
  resource_id      = aws_api_gateway_resource.job_id[count.index].id
  http_method      = "GET"
  authorization    = "NONE"
  api_key_required = true

  request_parameters = {
    "method.request.path.job_id" = true
  }
}

# ------------------------------------------------------------
# APIGW GET Method Responses
# ------------------------------------------------------------
resource "aws_api_gateway_method_response" "status_get_200" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.job_id[count.index].id
  http_method = aws_api_gateway_method.status_get_method[count.index].http_method
  status_code = "200"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = true
  }
}

resource "aws_api_gateway_method_response" "status_get_400" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  resource_id = aws_api_gateway_resource.job_id[count.index].id
  http_method = aws_api_gateway_method.status_get_method[count.index].http_method
  status_code = "400"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = true
  }
}

# ------------------------------------------------------------
# APIGW GET Integration Request - DynamoDB Get Query
# ------------------------------------------------------------
resource "aws_api_gateway_integration" "status_get_integration" {
  count                   = var.enable_default_methods ? 1 : 0
  rest_api_id             = aws_api_gateway_rest_api.this.id
  resource_id             = aws_api_gateway_resource.job_id[count.index].id
  http_method             = aws_api_gateway_method.status_get_method[count.index].http_method
  type                    = "AWS"
  uri                     = "arn:aws:apigateway:${data.aws_region.current.region}:dynamodb:action/Query"
  integration_http_method = "POST"
  credentials             = var.apigw_eventbridge_role_arn
  passthrough_behavior    = "WHEN_NO_TEMPLATES"

  request_templates = {
    "application/json" = <<-EOT
      {
        "TableName": "${var.dynamodb_table_name}",
        "KeyConditionExpression": "jobId = :v1",
        "ExpressionAttributeValues": {
          ":v1": {
            "S": "$util.urlDecode($input.params('job_id'))"
          }
        }
      }
    EOT
  }
}

# ------------------------------------------------------------
# APIGW GET Integration Response - DynamoDB Get Query
# ------------------------------------------------------------
resource "aws_api_gateway_integration_response" "status_get_200" {
  count             = var.enable_default_methods ? 1 : 0
  rest_api_id       = aws_api_gateway_rest_api.this.id
  resource_id       = aws_api_gateway_resource.job_id[count.index].id
  http_method       = aws_api_gateway_method.status_get_method[count.index].http_method
  status_code       = aws_api_gateway_method_response.status_get_200[count.index].status_code
  selection_pattern = ""

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = "'*'"
  }

  response_templates = {
    "application/json" = <<-EOT
      #set($inputRoot = $input.path('$'))
      {
        "job": [
          #foreach($field in $inputRoot.Items) {
            "jobId": "$field.jobId.S",
            "jobStatus": "$field.jobStatus.S",
            "projectName": "$field.projectName.S",
            "createdAt": "$field.createdAt.N",
            "expiresAt": "$field.expiresAt.N"
          }#if($foreach.hasNext),#end
          #end
        ]
      }
    EOT
  }

  depends_on = [aws_api_gateway_integration.status_get_integration]
}

resource "aws_api_gateway_integration_response" "status_get_400" {
  count             = var.enable_default_methods ? 1 : 0
  rest_api_id       = aws_api_gateway_rest_api.this.id
  resource_id       = aws_api_gateway_resource.job_id[count.index].id
  http_method       = aws_api_gateway_method.status_get_method[count.index].http_method
  status_code       = aws_api_gateway_method_response.status_get_400[count.index].status_code
  selection_pattern = "4\\d{2}"

  response_parameters = {
    "method.response.header.Access-Control-Allow-Origin" = "'*'"
  }

  depends_on = [aws_api_gateway_integration.status_get_integration]
}

# ------------------------------------------------------------
# Deployment
# ------------------------------------------------------------
resource "aws_api_gateway_deployment" "deploy" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  description = "CICD Terraform Deployment"

  depends_on = [
    aws_api_gateway_integration.run_post_int,
    aws_api_gateway_integration.run_options_int,
    aws_api_gateway_integration.status_get_integration,
  ]

  # Temporarily enable if you ever need to force a redeployment manually
  # Only if Terraform fails to detect changes on the deployment
  # triggers = {
  #   redeploy = timestamp()
  # }
}

# ------------------------------------------------------------
# Stage
# ------------------------------------------------------------
resource "aws_api_gateway_stage" "stage" {
  count         = var.enable_default_methods ? 1 : 0
  stage_name    = var.stage_name
  rest_api_id   = aws_api_gateway_rest_api.this.id
  deployment_id = aws_api_gateway_deployment.deploy[count.index].id
  description   = "${var.stage_name} Stage"
  tags = merge(var.tags, {
    Function     = "Stage"
    Project      = var.project_name
    ResourceType = "API gateway Stage"
  })
}

# ------------------------------------------------------------
# Method Settings
# ------------------------------------------------------------
resource "aws_api_gateway_method_settings" "all" {
  count       = var.enable_default_methods ? 1 : 0
  rest_api_id = aws_api_gateway_rest_api.this.id
  stage_name  = aws_api_gateway_stage.stage[count.index].stage_name
  method_path = "*/*" # wildcard for all resources and all methods

  settings {
    metrics_enabled    = true
    logging_level      = "INFO"
    data_trace_enabled = true
  }
}

# ------------------------------------------------------------
# APIGW Log Group
# ------------------------------------------------------------
resource "aws_cloudwatch_log_group" "api_logs" {
  name              = "API-Gateway-Execution-Logs_${aws_api_gateway_rest_api.this.id}/${var.stage_name}"
  retention_in_days = 0
}

# ------------------------------------------------------------
# APIGW API Key
# ------------------------------------------------------------
resource "aws_api_gateway_api_key" "job_runner" {
  count       = var.include_usage_plan_api_key ? 1 : 0
  name        = "jobRunnerApiKey-${var.project_name}-${var.stage_name}"
  description = "API Key to authenticate runapi script"
  enabled     = true
  value       = var.job_api_key_value
}

# ------------------------------------------------------------
# APIGW Usage Plan
# ------------------------------------------------------------
resource "aws_api_gateway_usage_plan" "job_runner" {
  count       = var.include_usage_plan_api_key ? 1 : 0
  name        = "usage-plan-${var.project_name}-${var.stage_name}"
  description = "Usage plan for job runner API key"

  throttle_settings {
    burst_limit = 200
    rate_limit  = 100
  }

  quota_settings {
    limit  = 5000
    offset = 2
    period = "MONTH"
  }
}

# ------------------------------------------------------------
# Attach APIKEY to Usage Plan
# ------------------------------------------------------------
resource "aws_api_gateway_usage_plan_key" "job_runner" {
  count         = var.include_usage_plan_api_key ? 1 : 0
  key_id        = aws_api_gateway_api_key.job_runner[count.index].id
  key_type      = "API_KEY"
  usage_plan_id = aws_api_gateway_usage_plan.job_runner[count.index].id
}


# ------------------------------------------------------------
# Custom Domain
# ------------------------------------------------------------
resource "aws_api_gateway_domain_name" "custom" {
  count                    = var.include_custom_domain ? 1 : 0
  domain_name              = "${var.api_custom_domain_name}.${var.environment}.ckr-api.com"
  regional_certificate_arn = var.acm_certificate_arn
  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

# # ------------------------------------------------------------
# # Base Path Mapping
# # ------------------------------------------------------------
resource "aws_api_gateway_base_path_mapping" "base_path" {
  count       = var.include_custom_domain ? 1 : 0
  domain_name = aws_api_gateway_domain_name.custom[count.index].domain_name
  api_id      = aws_api_gateway_rest_api.this.id
  stage_name  = aws_api_gateway_stage.stage[count.index].stage_name
  base_path   = var.apigw_base_path
}

# # ------------------------------------------------------------
# # Route 53 Record
# # ------------------------------------------------------------
resource "aws_route53_record" "apigw_dns" {
  count   = var.include_custom_domain ? 1 : 0
  zone_id = var.route53_hosted_zone_id
  name    = var.route_53_dns_name
  type    = var.route_53_type

  alias {
    name                   = aws_api_gateway_domain_name.custom[count.index].regional_domain_name
    zone_id                = aws_api_gateway_domain_name.custom[count.index].regional_zone_id
    evaluate_target_health = true
  }
}

# ------------------------------------------------------------
# APIGW Authorizer
# ------------------------------------------------------------
resource "aws_api_gateway_authorizer" "lambda_authorizer" {
  count                            = var.include_apigw_authorizer ? 1 : 0
  name                             = "PunchhLambdaAuth"
  rest_api_id                      = aws_api_gateway_rest_api.this.id
  type                             = "TOKEN"
  identity_source                  = "method.request.header.Authorization"
  authorizer_uri                   = var.apigw_authorizer_uri # EX. "arn:aws:apigateway:${var.region}:lambda:path/2015-03-31/functions/${var.lambda_arn}/invocations"
  authorizer_result_ttl_in_seconds = 300
}

# Data sources
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
