# ------------------------------------------------------------
# Project: shared-resources
# Shared infrastructure for all integration projects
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
# Secrets Manager - Shared networking config
# Reads VPC ID and private subnet IDs from the shared flatconfig secret
# ------------------------------------------------------------
module "shared_secrets" {
  source      = "../../modules/secretsmanager"
  secret_name = "CKE/integrations/pipeline/shared/flatconfig"
}

locals {
  vpc_id             = module.shared_secrets.secret_json["${var.environment}.networking.VPC_ID"]
  private_subnet_ids = split(",", module.shared_secrets.secret_json["${var.environment}.networking.PRIVATE_SUBNET_IDS"])
}

# ------------------------------------------------------------
# Shared DynamoDB Job Status Table
# ------------------------------------------------------------
module "dynamodb" {
  source = "../../modules/dynamodb"

  name_suffix = "jobstatus"
  hash_key    = var.dynamodb_hash_key
  common      = module.common
}

# ------------------------------------------------------------
# ECS Cluster for Short-Running Fargate Python Jobs
# Projects create their own task definitions on this shared cluster
# ------------------------------------------------------------
module "ecs_job_runner" {
  source = "../../modules/ecs"

  cluster_name = "${module.common.project_service}-jobrunner"

  # No task definition - projects create their own
  create_task_definition = false

  # Network configuration (sourced from Secrets Manager)
  vpc_id     = local.vpc_id
  subnet_ids = local.private_subnet_ids

  # Capacity providers for cost optimization
  capacity_providers  = ["FARGATE", "FARGATE_SPOT"]
  fargate_weight      = 30
  fargate_spot_weight = 70

  # Optional ingress rules (none by default for security)
  ingress_rules = var.ecs_ingress_rules

  log_retention_days = 30
  tags               = module.common.standard_tags
}

# ------------------------------------------------------------
# EventBridge Custom Bus for Job Runner
# ------------------------------------------------------------
resource "aws_cloudwatch_event_bus" "jobrunner" {
  name = "${module.common.project_service}-jobrunner"
  tags = module.common.standard_tags
}

# ------------------------------------------------------------
# Data Source: Existing cross-account deployment role
# This role already has all required permissions (EventBridge PutEvents,
# DynamoDB reads, Lambda invocations, etc.)
# ------------------------------------------------------------
data "aws_iam_role" "cross_account" {
  name = "cross-account-role-serverless-deployment"
}

# ------------------------------------------------------------
# API Gateway for Job Runner (JAMS API)
# POST /jams/run/{project_name}  → EventBridge
# GET  /jams/status/{project_name}/{job_id} → DynamoDB Query (direct integration)
# ------------------------------------------------------------
module "apigateway" {
  source = "../../modules/apigateway"

  project_name = "${module.common.project_service}-jobrunner"
  environment  = var.environment
  tags         = module.common.standard_tags

  enable_default_methods     = true
  stage_name                 = var.apigw_stage_name
  include_usage_plan_api_key = true

  # GET /jams/status → direct DynamoDB Query (no Lambda)
  dynamodb_table_name = module.dynamodb.table_name

  # POST /jams/run → EventBridge
  use_eventbridge_integration = true
  eventbridge_bus_name        = aws_cloudwatch_event_bus.jobrunner.name
  apigw_eventbridge_role_arn  = data.aws_iam_role.cross_account.arn
}
