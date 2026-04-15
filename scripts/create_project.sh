#!/bin/bash
set -e

# ============================================================
# Create Project Script
# Creates a new Terraform project using the new naming pattern
# ============================================================

ROOT_DIR=$(git rev-parse --show-toplevel)
PROJECTS_DIR="$ROOT_DIR/projects"

# Check arguments
if [ $# -lt 2 ]; then
  echo "Usage: $0 <gh_repo> <project_name>"
  echo ""
  echo "Example:"
  echo "  $0 AWS-MyNewProject my-new-project"
  echo ""
  echo "Parameters:"
  echo "  gh_repo      - GitHub repository name (becomes folder name)"
  echo "  project_name - Project name (will be formatted: lowercase, no spaces/hyphens, max 20 chars)"
  exit 1
fi

GH_REPO="$1"
PROJECT_NAME_RAW="$2"

# Format project_name: lowercase, remove spaces and hyphens, max 20 chars
PROJECT_NAME=$(echo "$PROJECT_NAME_RAW" | tr '[:upper:]' '[:lower:]' | tr -d ' -' | cut -c1-20)

echo "=========================================="
echo "  Terraform Project Creator"
echo "=========================================="
echo ""
echo "GitHub Repo:    $GH_REPO"
echo "Project Name:   $PROJECT_NAME (formatted from: $PROJECT_NAME_RAW)"
echo "Company:        CKE"
echo "Team:           integrations"
echo ""

PROJECT_PATH="$PROJECTS_DIR/$GH_REPO"

# Check if project already exists
if [ -d "$PROJECT_PATH" ]; then
  echo "ERROR: Project directory already exists: $PROJECT_PATH"
  exit 1
fi

# ============================================================
# Interactive Prompts
# ============================================================

echo "Select resource type:"
echo "  1) Lambda (serverless function)"
echo "  2) ECS Task (Fargate container)"
echo ""
read -p "Enter choice (1 or 2): " RESOURCE_CHOICE

case $RESOURCE_CHOICE in
  1)
    RESOURCE_TYPE="lambda"
    echo "Selected: Lambda"
    ;;
  2)
    RESOURCE_TYPE="ecs"
    echo "Selected: ECS Task"
    ;;
  *)
    echo "ERROR: Invalid choice"
    exit 1
    ;;
esac

echo ""
read -p "Include Firehose for Snowflake streaming? (y/n): " INCLUDE_FIREHOSE

if [[ "$INCLUDE_FIREHOSE" == "y" || "$INCLUDE_FIREHOSE" == "Y" ]]; then
  FIREHOSE_INCLUDED=true
  echo "Selected: Yes - Firehose will be included"
else
  FIREHOSE_INCLUDED=false
  echo "Selected: No - Firehose will not be included"
fi

echo ""
echo "=========================================="
echo "  Creating project structure..."
echo "=========================================="

# ============================================================
# Create Directory Structure
# ============================================================
mkdir -p "$PROJECT_PATH/config"
mkdir -p "$PROJECT_PATH/environments/dev"
mkdir -p "$PROJECT_PATH/environments/test"
mkdir -p "$PROJECT_PATH/environments/prod"
mkdir -p "$PROJECT_PATH/scripts/environments"

echo "Created project folders"

# ============================================================
# Create backend.tf
# ============================================================
cat > "$PROJECT_PATH/backend.tf" <<'EOF'
terraform {
  backend "s3" {}
}
EOF

echo "Created backend.tf"

# ============================================================
# Create backend config files
# ============================================================
for ENV in dev test prod; do
  if [[ "$ENV" == "prod" ]]; then
    BUCKET_NAME="cke-integrations-terraform-state"
  else
    BUCKET_NAME="${ENV}cke-integrations-terraform-state"
  fi
  
  cat > "$PROJECT_PATH/config/$ENV.config" <<EOF
bucket         = "$BUCKET_NAME"
key            = "$GH_REPO/$ENV/terraform.tfstate"
region         = "us-east-2"
dynamodb_table = "terraform-locks"
EOF
done

echo "Created backend config files"

# ============================================================
# Create variables.tf
# ============================================================
cat > "$PROJECT_PATH/variables.tf" <<'EOF'
# Global variables
variable "company" {
  type    = string
  default = "CKE"
}

variable "team" {
  type    = string
  default = "integrations"
}

variable "project_name" {
  type = string
}

variable "environment" {
  type = string
}

variable "aws_region" {
  type    = string
  default = "us-east-2"
}

variable "account_id" {
  type = number
}

variable "tags" {
  type    = map(string)
  default = {}
}

# Terraform State Configuration
variable "terraform_state_bucket" {
  description = "S3 bucket for Terraform state"
  type        = string
}

# Secrets
variable "github_token" {
  type      = string
  sensitive = true
}
EOF

# Add resource-specific variables
if [[ "$RESOURCE_TYPE" == "lambda" ]]; then
  cat >> "$PROJECT_PATH/variables.tf" <<'EOF'

# Lambda Configuration
variable "lambda_source_repo" {
  type = string
}

variable "lambda_source_code_branch" {
  type = string
}

variable "lambda_memory_size" {
  type    = number
  default = 512
}

variable "lambda_timeout" {
  type    = number
  default = 900
}
EOF
else
  cat >> "$PROJECT_PATH/variables.tf" <<'EOF'

# ECS Configuration
variable "task_cpu" {
  type    = number
  default = 256
}

variable "task_memory" {
  type    = number
  default = 512
}

variable "ecr_image_uri" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "vpc_id" {
  type = string
}
EOF
fi

if [[ "$FIREHOSE_INCLUDED" == true ]]; then
  cat >> "$PROJECT_PATH/variables.tf" <<'EOF'

# Firehose Configuration
variable "snowflake_account_url" {
  type = string
}

variable "snowflake_user" {
  type = string
}

variable "snowflake_private_key" {
  type      = string
  sensitive = true
}

variable "snowflake_key_passphrase" {
  type      = string
  sensitive = true
}

variable "snowflake_database" {
  type = string
}

variable "snowflake_schema" {
  type = string
}

variable "snowflake_table" {
  type = string
}

variable "snowflake_role" {
  type = string
}

variable "firehose_content_column_name" {
  type    = string
  default = "SOURCE_JSON"
}

variable "firehose_meta_data_column_name" {
  type    = string
  default = "METADATA_JSON"
}

variable "firehose_data_loading_option" {
  type    = string
  default = "VARIANT_CONTENT_AND_METADATA_MAPPING"
}

variable "firehose_s3_backup_mode" {
  type    = string
  default = "FailedDataOnly"
}

variable "firehose_snowflake_buffering_interval" {
  type    = number
  default = 0
}

variable "firehose_snowflake_buffering_size" {
  type    = number
  default = 128
}

variable "firehose_retry_duration_seconds" {
  type    = number
  default = 3
}
EOF
fi

echo "Created variables.tf"

# ============================================================
# Create main.tf
# ============================================================
cat > "$PROJECT_PATH/main.tf" <<EOF
# ------------------------------------------------------------
# Project: $GH_REPO
# Auto-generated Terraform template
# ------------------------------------------------------------

module "common" {
  source = "../../modules/common"

  company     = var.company
  team        = var.team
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
    key    = "shared-resources/terraform.tfstate"
    region = var.aws_region
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
EOF

# Add Lambda or ECS resources
if [[ "$RESOURCE_TYPE" == "lambda" ]]; then
  cat >> "$PROJECT_PATH/main.tf" <<'EOF'

# ------------------------------------------------------------
# Lambda Function
# ------------------------------------------------------------
module "lambda" {
  source = "../../modules/lambda"

  name_suffix                         = "main"
  description                         = "${var.project_name} Lambda function"
  handler                             = "src/main.lambda_handler"
  runtime                             = "python3.11"
  memory_size                         = var.lambda_memory_size
  timeout                             = var.lambda_timeout
  environment                         = var.environment
  role_arn                            = data.terraform_remote_state.shared_resources.outputs.ecs_execution_role_arn
  lambda_source_repo                  = var.lambda_source_repo
  lambda_source_code_branch           = var.lambda_source_code_branch
  lambda_source_code_path             = "src"
  lambda_requirments_source_code_path = "src"
  deployment_type                     = "zip"
  skip_lambda_archive_build           = false
  common                              = module.common

  github_token = var.github_token

  source_dir = "${path.root}/src/"

  environment_variables = {
    LOGLEVEL   = "INFO"
    DEPLOY_ENV = var.environment
    PROJECT_NAME = var.project_name
  }
}

# ------------------------------------------------------------
# EventBridge Rule for Lambda Jobs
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
# EventBridge Target - Lambda
# ------------------------------------------------------------
resource "aws_cloudwatch_event_target" "lambda" {
  rule           = aws_cloudwatch_event_rule.job_trigger.name
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name
  target_id      = "${var.project_name}-lambda-target"
  arn            = module.lambda.lambda_arn
}
EOF
else
  cat >> "$PROJECT_PATH/main.tf" <<'EOF'

# ------------------------------------------------------------
# ECS Task Definition
# ------------------------------------------------------------
resource "aws_ecs_task_definition" "main" {
  family                   = "${module.common.project_service}-task"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = var.task_cpu
  memory                   = var.task_memory
  execution_role_arn       = data.terraform_remote_state.shared_resources.outputs.ecs_execution_role_arn

  container_definitions = jsonencode([
    {
      name  = "main-container"
      image = var.ecr_image_uri

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = data.terraform_remote_state.shared_resources.outputs.ecs_cluster_name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = var.project_name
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
# EventBridge Rule for ECS Jobs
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
# ------------------------------------------------------------
resource "aws_cloudwatch_event_target" "ecs_task" {
  rule           = aws_cloudwatch_event_rule.job_trigger.name
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name
  target_id      = "${var.project_name}-ecs-task"
  arn            = data.terraform_remote_state.shared_resources.outputs.ecs_cluster_arn
  role_arn       = data.terraform_remote_state.shared_resources.outputs.ecs_execution_role_arn

  ecs_target {
    task_definition_arn = aws_ecs_task_definition.main.arn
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
        name    = "main-container"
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
EOF
fi

# Add Firehose resources if included
if [[ "$FIREHOSE_INCLUDED" == true ]]; then
  cat >> "$PROJECT_PATH/main.tf" <<'EOF'

# ------------------------------------------------------------
# IAM Role for EventBridge to Firehose
# ------------------------------------------------------------
module "firehose_eventbridge_role" {
  source = "../../modules/iam"

  name_suffix                = "firehose-role"
  assume_role_principal_type = "Service"
  assume_role_principals     = ["events.amazonaws.com"]

  policy_name = "AllowPutToFirehose"
  policy_actions = [
    "firehose:PutRecord",
    "firehose:PutRecordBatch"
  ]
  policy_resources = [module.firehose_delivery_stream.delivery_stream_arn]

  environment = var.environment
  common      = module.common
}

# ------------------------------------------------------------
# EventBridge Rule for Firehose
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
# ------------------------------------------------------------
resource "aws_cloudwatch_event_target" "firehose" {
  rule           = aws_cloudwatch_event_rule.firehose_trigger.name
  event_bus_name = data.terraform_remote_state.shared_resources.outputs.eventbridge_bus_name
  target_id      = "${var.project_name}-firehose-target"
  arn            = module.firehose_delivery_stream.delivery_stream_arn
  role_arn       = module.firehose_eventbridge_role.role_arn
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

  role_arn = data.terraform_remote_state.shared_resources.outputs.ecs_execution_role_arn

  s3_buffering_size     = 1
  s3_buffering_interval = 60
  s3_compression_format = "GZIP"
  firehose_s3_bucket    = lower("${var.company}-${var.team}-${var.environment}-${var.project_name}-firehose")

  project_name = var.project_name
  environment  = var.environment
  tags         = module.common.standard_tags
}
EOF
fi

# Add Secrets Manager (always included)
cat >> "$PROJECT_PATH/main.tf" <<'EOF'

# ------------------------------------------------------------
# Secrets Manager Module - Shared
# ------------------------------------------------------------
module "shared_secret" {
  source      = "../../modules/secretsmanager"
  secret_name = "${var.company}/${var.team}/pipeline/shared/flatconfig"
}
EOF

echo "Created main.tf"

# ============================================================
# Create outputs.tf
# ============================================================
cat > "$PROJECT_PATH/outputs.tf" <<'EOF'
# Project Outputs
output "project_service" {
  description = "Project service identifier"
  value       = module.common.project_service
}

output "eventbridge_rule_arn" {
  description = "ARN of the EventBridge rule"
  value       = aws_cloudwatch_event_rule.job_trigger.arn
}
EOF

if [[ "$RESOURCE_TYPE" == "lambda" ]]; then
  cat >> "$PROJECT_PATH/outputs.tf" <<'EOF'

output "lambda_arn" {
  description = "ARN of the Lambda function"
  value       = module.lambda.lambda_arn
}

output "lambda_name" {
  description = "Name of the Lambda function"
  value       = module.lambda.lambda_name
}
EOF
else
  cat >> "$PROJECT_PATH/outputs.tf" <<'EOF'

output "task_definition_arn" {
  description = "ARN of the ECS task definition"
  value       = aws_ecs_task_definition.main.arn
}

output "task_definition_family" {
  description = "Family of the ECS task definition"
  value       = aws_ecs_task_definition.main.family
}
EOF
fi

if [[ "$FIREHOSE_INCLUDED" == true ]]; then
  cat >> "$PROJECT_PATH/outputs.tf" <<'EOF'

output "firehose_delivery_stream_arn" {
  description = "ARN of the Firehose delivery stream"
  value       = module.firehose_delivery_stream.delivery_stream_arn
}

output "firehose_delivery_stream_name" {
  description = "Name of the Firehose delivery stream"
  value       = module.firehose_delivery_stream.delivery_stream_name
}
EOF
fi

echo "Created outputs.tf"

# ============================================================
# Create environment tfvars files
# ============================================================
for ENV in dev test prod; do
  case "$ENV" in
    dev)
      ENV_REGION="us-east-2"
      ENV_ACCOUNT_ID=853641056903
      LAMBDA_BRANCH="DEV"
      ;;
    test)
      ENV_REGION="us-east-2"
      ENV_ACCOUNT_ID=814214226142
      LAMBDA_BRANCH="TEST"
      ;;
    prod)
      ENV_REGION="us-east-2"
      ENV_ACCOUNT_ID=903063718783
      LAMBDA_BRANCH="PROD"
      ;;
  esac

  cat > "$PROJECT_PATH/environments/$ENV/$ENV.tfvars" <<EOF
# Environment-specific variables for $ENV

environment   = "$ENV"
aws_region    = "$ENV_REGION"
account_id    = $ENV_ACCOUNT_ID
project_name  = "$PROJECT_NAME"

terraform_state_bucket = "${ENV}cke-integrations-terraform-state"

EOF

  if [[ "$RESOURCE_TYPE" == "lambda" ]]; then
    cat >> "$PROJECT_PATH/environments/$ENV/$ENV.tfvars" <<EOF
# Lambda configuration
lambda_source_repo        = "$GH_REPO"
lambda_source_code_branch = "$LAMBDA_BRANCH"
lambda_memory_size        = 512
lambda_timeout            = 900

EOF
  else
    # Set ECR tag based on environment
    case "$ENV" in
      dev)  ECR_TAG="latest-DEV" ;;
      test) ECR_TAG="latest-TEST" ;;
      prod) ECR_TAG="latest-main" ;;
    esac

    cat >> "$PROJECT_PATH/environments/$ENV/$ENV.tfvars" <<EOF
# ECS configuration
task_cpu    = 256
task_memory = 512
ecr_image_uri = "$ENV_ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/cke-integrations-imagerepo-$(echo $PROJECT_NAME | tr -d '-'):$ECR_TAG"

EOF
  fi

  if [[ "$FIREHOSE_INCLUDED" == true ]]; then
    cat >> "$PROJECT_PATH/environments/$ENV/$ENV.tfvars" <<EOF
# Firehose configuration (from Secrets Manager)
snowflake_account_url    = ""  # Populated from secrets
snowflake_user           = ""  # Populated from secrets
snowflake_private_key    = ""  # Populated from secrets
snowflake_key_passphrase = ""  # Populated from secrets
snowflake_database       = ""  # Populated from secrets
snowflake_schema         = ""  # Populated from secrets
snowflake_table          = ""  # Populated from secrets
snowflake_role           = ""  # Populated from secrets

firehose_content_column_name           = "SOURCE_JSON"
firehose_meta_data_column_name         = "METADATA_JSON"
firehose_data_loading_option           = "VARIANT_CONTENT_AND_METADATA_MAPPING"
firehose_s3_backup_mode                = "FailedDataOnly"
firehose_snowflake_buffering_interval  = 0
firehose_snowflake_buffering_size      = 128
firehose_retry_duration_seconds        = 3

EOF
  fi

  cat >> "$PROJECT_PATH/environments/$ENV/$ENV.tfvars" <<'EOF'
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
EOF

  # Update Environment in tags
  sed -i "s/Environment       = \"dev\"/Environment       = \"$ENV\"/" "$PROJECT_PATH/environments/$ENV/$ENV.tfvars"

done

echo "Created environment tfvars files"

# ============================================================
# Copy import scripts
# ============================================================
if [ -f "$ROOT_DIR/scripts/import_ids.json" ]; then
  for ENV in dev test prod; do
    cp "$ROOT_DIR/scripts/import_ids.json" "$PROJECT_PATH/scripts/environments/${ENV}_import_ids.json"
  done
  echo "Copied import_ids.json templates"
fi

if [ -f "$ROOT_DIR/scripts/run_imports.sh" ]; then
  cp "$ROOT_DIR/scripts/run_imports.sh" "$PROJECT_PATH/scripts/"
  chmod +x "$PROJECT_PATH/scripts/run_imports.sh"
  echo "Copied run_imports.sh"
fi

# ============================================================
# Update GitHub Workflow
# ============================================================
WORKFLOW_FILE="$ROOT_DIR/.github/workflows/terraform-deploy.yml"

if [ -f "$WORKFLOW_FILE" ]; then
  if ! grep -qE "^[[:space:]]*-[[:space:]]*$GH_REPO[[:space:]]*$" "$WORKFLOW_FILE"; then
    TMP_FILE=$(mktemp)
    awk -v proj="$GH_REPO" '
      BEGIN { in_options=0; inserted=0 }
      {
        print $0
        if ($0 ~ /^[[:space:]]*options:/) {
          in_options=1
          next
        }
        if (in_options && inserted==0) {
          match($0, /^[[:space:]]*/); indent=substr($0, 1, RLENGTH)
          indent = substr(indent, 1, length(indent)-2)
          print indent "  - " proj
          inserted=1
          in_options=0
        }
      }
    ' "$WORKFLOW_FILE" > "$TMP_FILE"
    mv "$TMP_FILE" "$WORKFLOW_FILE"
    echo "Added '$GH_REPO' to GitHub Actions workflow"
  else
    echo "'$GH_REPO' already exists in GitHub Actions workflow"
  fi
fi

# ============================================================
# Summary
# ============================================================
echo ""
echo "=========================================="
echo "  Project Successfully Created!"
echo "=========================================="
echo ""
echo "Location:        $PROJECT_PATH"
echo "Project Name:    $PROJECT_NAME"
echo "Resource Type:   $RESOURCE_TYPE"
echo "Firehose:        $FIREHOSE_INCLUDED"
echo ""
echo "Next Steps:"
echo "  1. cd $PROJECT_PATH"
echo "  2. Edit environments/dev/dev.tfvars with your values"
echo "  3. make init PROJECT=$GH_REPO ENV=dev"
echo "  4. make plan PROJECT=$GH_REPO ENV=dev"
echo "  5. make apply PROJECT=$GH_REPO ENV=dev"
echo ""