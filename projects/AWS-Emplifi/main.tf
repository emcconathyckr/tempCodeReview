# ------------------------------------------------------------
# Project: AWS-Emplifi
# Social media analytics integration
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
# Data Sources - Shared Resources
# ------------------------------------------------------------
data "terraform_remote_state" "shared_resources" {
  backend = "s3"
  config = {
    bucket = var.terraform_state_bucket
    key    = "shared-resources/${var.environment}/terraform.tfstate"
    region = var.aws_region
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# ------------------------------------------------------------
# Data Source: Existing cross-account deployment role
# This role already has all required permissions for Firehose delivery,
# EventBridge targets, etc.
# ------------------------------------------------------------
data "aws_iam_role" "cross_account" {
  name = "cross-account-role-serverless-deployment"
}

# ------------------------------------------------------------
# ECS Task Definition for Emplifi Extract Job
# Uses shared cluster and execution role
# ------------------------------------------------------------
resource "aws_ecs_task_definition" "emplifi" {
  family                   = "${module.common.project_service}-task"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  execution_role_arn       = data.terraform_remote_state.shared_resources.outputs.ecs_execution_role_arn

  container_definitions = jsonencode([
    {
      name  = "emplifi-container"
      image = var.ecr_image_uri

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = data.terraform_remote_state.shared_resources.outputs.ecs_cluster_name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "emplifi"
        }
      }

      environment = [
        {
          name  = "PROJECT_NAME"
          value = var.project_name
        },
        {
          name  = "ENVIRONMENT"
          value = var.environment
        }
      ]

      essential = true
    }
  ])

  tags = module.common.standard_tags
}

# ------------------------------------------------------------
# EventBridge Rule for Emplifi Jobs
# Filters events by project name
# ------------------------------------------------------------
resource "aws_cloudwatch_event_rule" "job_trigger" {
  name           = "${module.common.project_service}-job-trigger"
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name

  event_pattern = jsonencode({
    source      = ["api-gateway-source"]
    detail-type = ["ecs-task-trigger"]
    detail = {
      "container-info" = {
        project_name = [var.project_name]
      }
    }
  })

  tags = module.common.standard_tags
}

# ------------------------------------------------------------
# EventBridge Target - ECS Task
# Uses shared cluster and security group
# ------------------------------------------------------------
resource "aws_cloudwatch_event_target" "ecs_task" {
  rule           = aws_cloudwatch_event_rule.job_trigger.name
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name
  target_id      = "${var.project_name}-ecs-task"
  arn            = data.terraform_remote_state.shared_resources.outputs.ecs_cluster_arn
  role_arn       = data.aws_iam_role.cross_account.arn

  ecs_target {
    task_definition_arn = aws_ecs_task_definition.emplifi.arn
    launch_type         = "FARGATE"
    platform_version    = "LATEST"

    network_configuration {
      subnets         = var.private_subnet_ids
      security_groups = [data.terraform_remote_state.shared_resources.outputs.ecs_security_group_id]
    }
  }

  input_transformer {
    input_paths = {
      project_name = "$.detail.container-info.project_name"
      cmd          = "$.detail.container-info.cmd"
      job_id       = "$.detail.job.id"
    }

    input_template = jsonencode({
      containerOverrides = [{
        name    = "emplifi-container"
        command = ["<cmd>"]
        environment = [
          {
            name  = "PROJECT_NAME"
            value = "<project_name>"
          },
          {
            name  = "JOB_ID"
            value = "<job_id>"
          }
        ]
      }]
    })
  }
}

# ------------------------------------------------------------
# EventBridge Rule for Firehose (streams all events to Snowflake)
# ------------------------------------------------------------
resource "aws_cloudwatch_event_rule" "firehose_trigger" {
  name           = "${module.common.project_service}-firehose-trigger"
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name

  event_pattern = jsonencode({
    source      = ["api-gateway-source"]
    detail-type = ["ecs-task-trigger"]
    detail = {
      "container-info" = {
        project_name = [var.project_name]
      }
    }
  })

  tags = module.common.standard_tags
}

# ------------------------------------------------------------
# EventBridge Target - Firehose
# Streams events to Snowflake
# ------------------------------------------------------------
resource "aws_cloudwatch_event_target" "firehose" {
  rule           = aws_cloudwatch_event_rule.firehose_trigger.name
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name
  target_id      = "${var.project_name}-firehose-target"
  arn            = module.firehose_delivery_stream.delivery_stream_arn
  role_arn       = data.aws_iam_role.cross_account.arn
}

# ------------------------------------------------------------
# Firehose Delivery Stream to Snowflake
# ------------------------------------------------------------
module "firehose_delivery_stream" {
  source = "../../modules/firehose"

  delivery_stream_name = "${module.common.project_service}-streamloaddata"

  log_group_name             = "/aws/kinesisfirehose/${module.common.project_service}-streamloaddata"
  log_retention_days         = 7
  cloudwatch_logging_enabled = true

  # Snowflake configuration from secrets
  snowflake_account_url         = var.snowflake_account_url
  snowflake_user                = var.snowflake_user
  snowflake_private_key         = var.snowflake_private_key
  snowflake_key_passphrase      = var.snowflake_key_passphrase
  snowflake_database            = var.snowflake_database
  snowflake_schema              = var.snowflake_schema
  snowflake_table               = var.snowflake_table
  snowflake_role                = var.snowflake_role
  snowflake_role_enabled        = true
  snowflake_role_config_enabled = true

  content_column_name   = var.firehose_content_column_name
  meta_data_column_name = var.firehose_meta_data_column_name
  data_loading_option   = var.firehose_data_loading_option
  s3_backup_mode        = var.firehose_s3_backup_mode

  snowflake_buffering_interval = var.firehose_snowflake_buffering_interval
  snowflake_buffering_size     = var.firehose_snowflake_buffering_size
  retry_duration_seconds       = var.firehose_retry_duration_seconds

  role_arn = data.aws_iam_role.cross_account.arn

  s3_buffering_size     = 1
  s3_buffering_interval = 60
  s3_compression_format = "GZIP"
  firehose_s3_bucket    = lower("${var.company}-${var.team}-${var.environment}-${var.project_name}-firehose")

  project_name = var.project_name
  environment  = var.environment
  tags         = module.common.standard_tags
}
