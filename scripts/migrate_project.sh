#!/bin/bash
set -e

ROOT_DIR=$(git rev-parse --show-toplevel)
MODULE_DIR="$ROOT_DIR/modules"
PROJECTS_DIR="$ROOT_DIR/projects"
CONFIG_DIR="$ROOT_DIR/config"

echo "Terraform Project Creator"
echo "----------------------------"

read -p "Enter project name (example: aws-punchh): " PROJECT_NAME

echo "Select resources to include (space-separated, e.g. 'lambda apigateway dynamodb eventbridge')"
echo "Options: lambda apigateway dynamodb eventbridge firehose iam"
read -a RESOURCES

PROJECT_PATH="$PROJECTS_DIR/$PROJECT_NAME"

mkdir -p "$PROJECT_PATH"
mkdir -p "$PROJECT_PATH/config"

echo "-----------------------------------------------------------------------------------------------------------"
echo "Created project folders:"
echo "  - $PROJECT_PATH"

#############################################
# Create backend config files
#############################################
for ENV in dev test prod; do

if [[ "$ENV" == "prod" ]]; then
  BUCKET_NAME="cke-integrations-terraform-state"
else
  BUCKET_NAME="${ENV}cke-integrations-terraform-state"
fi
cat > "$PROJECT_PATH/config/$ENV.config" <<EOF
bucket         = "$BUCKET_NAME"
key            = "$PROJECT_NAME/$ENV/terraform.tfstate"
region         = "us-east-2"
dynamodb_table = "terraform-locks"
EOF
done

echo "-----------------------------------------------------------------------------------------------------------"
echo "Created backend config templates"

#############################################
# Generate backend.tf
#############################################
cat > "$PROJECT_PATH/backend.tf" <<EOF
terraform {
  backend "s3" {}
}
EOF


#############################################
# Start variables.tf
#############################################
VARIABLES_FILE="$PROJECT_PATH/variables.tf"

cat > "$VARIABLES_FILE" <<EOF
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
  type = map(string)
}
EOF

echo "" >> "$VARIABLES_FILE"


#############################################
# Generate outputs.tf
#############################################
cat > "$PROJECT_PATH/outputs.tf" <<EOF
# Add outputs here as needed
EOF


#############################################
# Build main.tf
#############################################
MAIN_FILE="$PROJECT_PATH/main.tf"
touch "$MAIN_FILE"

echo '# ------------------------------------------------------------' >> $MAIN_FILE
echo "# Project: $PROJECT_NAME" >> $MAIN_FILE
echo "# Auto-generated Terraform template" >> $MAIN_FILE
echo '# ------------------------------------------------------------' >> $MAIN_FILE
echo "" >> $MAIN_FILE

cat >> "$MAIN_FILE" <<EOF
locals {
  project_service = "\${var.company}-\${var.team}-\${var.project_name}"
}
EOF

echo "" >> "$MAIN_FILE"



###########################################################
# MODULES
# Add variables to variables.tf AND module blocks to main.tf
###########################################################

######################
# Lambda
######################
if [[ " ${RESOURCES[@]} " =~ " lambda " ]]; then

cat >> "$VARIABLES_FILE" <<EOF

# Lambda variables
variable "lambda_runtime" {
  type    = string
  default = "python3.11"
}

variable "lambda_timeout" {
  type    = number
  default = 900
}

variable "lambda_memory_size" {
  type    = number
  default = 1024
}

variable "lambda_role_arn" {
  type    = string
  default = ""
}

variable "lambda_source_dir" {
  type = string
}

variable "lambda_environment_variables" {
  type = map(string)
  default = {
    LOGLEVEL = "INFO"
  }
}

variable "lambda_source_repo" {
  type = string
}

variable "lambda_source_code_branch" {
  type = string
}

variable "github_token" {
  type = string
}

variable "lambda_requirments_source_code_path" {
  type = string
}

variable "lambda_source_code_path" {
  type = string
}

EOF

cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# Lambda Module
# ------------------------------------------------------------
module "lambda" {
  source         = "../../modules/lambda"
  function_name  = ""
  handler        = ""
  description    = ""

  source_dir = ""

  runtime        = var.lambda_runtime
  timeout        = var.lambda_timeout
  memory_size    = var.lambda_memory_size
  role_arn       = var.lambda_role_arn
  environment    = var.environment
  environment_variables = {
    LOGLEVEL            = "INFO"
    DEPLOY_ENV          = var.environment
  }

  project_name     = var.project_name
  lambda_source_repo = var.lambda_source_repo
  lambda_source_code_branch = var.lambda_source_code_branch
  lambda_source_code_path = var.lambda_source_code_path
  lambda_requirments_source_code_path = var.lambda_requirments_source_code_path


  project_service  = local.project_service
  github_token     = module.aws_shared_secrets.secret_json["\${var.environment}.github.GITHUB_OAUTH_TOKEN"]
  tags             = var.tags
}
EOF
fi


######################
# API Gateway
######################
if [[ " ${RESOURCES[@]} " =~ " apigateway " ]]; then

cat >> "$VARIABLES_FILE" <<EOF

# API Gateway variables
variable "apigw_description" {
  type    = string
  default = "API Gateway for project"
}

variable "apigw_post_run_integration_uri" {
  type = string
}

variable "apigw_get_status_integration_uri" {
  type = string
}

variable "apigw_stage_name" {
  type = string
}
EOF

cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# API Gateway Module
# ------------------------------------------------------------
module "apigateway" {
  source = "../../modules/apigateway"

  project_name = var.project_name
  tags         = var.tags

  enable_default_methods = true
  post_run_integration_uri = var.apigw_post_run_integration_uri
  get_status_integration_uri = var.apigw_get_status_integration_uri

  stage_name = var.apigw_stage_name
  include_usage_plan_api_key = true
}
EOF
fi


######################
# DynamoDB
######################
if [[ " ${RESOURCES[@]} " =~ " dynamodb " ]]; then

cat >> "$VARIABLES_FILE" <<EOF

# DynamoDB variables
variable "dynamodb_table_name" {
  type    = string
  default = ""
}

variable "dynamodb_hash_key" {
  type    = string
  default = "id"
}

variable "dynamodb_read_capacity" {
  type    = number
  default = 5
}

variable "dynamodb_write_capacity" {
  type    = number
  default = 5
}
EOF

cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# DynamoDB Module
# ------------------------------------------------------------
module "dynamodb" {
  source = "../../modules/dynamodb"

  table_name      = var.dynamodb_table_name
  hash_key        = var.dynamodb_hash_key
  read_capacity   = var.dynamodb_read_capacity
  write_capacity  = var.dynamodb_write_capacity

  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}
EOF
fi


######################
# EventBridge
######################
if [[ " ${RESOURCES[@]} " =~ " eventbridge " ]]; then

cat >> "$VARIABLES_FILE" <<EOF

# EventBridge variables
variable "eventbridge_bus_name" {
  type = string
}

variable "eventbridge_rule_name" {
  type = string
}

variable "eventbridge_rule_source" {
  type    = string
  default = "custom.source"
}

variable "eventbridge_target_id" {
  type = string
}

variable "eventbridge_delivery_stream_arn" {
  type = string
}

variable "eventbridge_firehose_role_arn" {
  type = string
}
EOF

cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# EventBridge Module
# ------------------------------------------------------------
module "eventbridge" {
  source = "../../modules/eventbridge"

  event_bus_name       = var.eventbridge_bus_name
  event_bus_rule_name  = var.eventbridge_rule_name
  event_rule_source    = var.eventbridge_rule_source
  event_rule_target_id = var.eventbridge_target_id

  delivery_stream_arn = var.eventbridge_delivery_stream_arn
  firehose_role_arn   = var.eventbridge_firehose_role_arn

  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}
EOF
fi


######################
# Firehose
######################
if [[ " ${RESOURCES[@]} " =~ " firehose " ]]; then

cat >> "$VARIABLES_FILE" <<EOF

# Firehose variables
variable "firehose_stream_name" {
  type = string
}

variable "firehose_s3_bucket" {
  type = string
}

variable "firehose_retry_duration_seconds" {
  type    = number
  default = 300
}

variable "snowflake_account_url" {
  type = string
}

variable "snowflake_table" {
  type = string
}

variable "snowflake_role" {
  type = string
}

variable "snowflake_schema" {
  type = string
}

variable "snowflake_key_passphrase" {
  type = string
}

variable "snowflake_role_enabled" {
  type = bool
  default = true
}

variable "snowflake_buffering_size" {
  type    = number
  default = 1000
}

variable "firehose_meta_data_column_name" {
  type = string
  default = "METADATA_JSON"
}

variable "firehose_content_column_name" {
  type = string
  default = "SOURCE_JSON"
}

variable "firehose_role_arn" {
  type = string
}

variable "firehose_s3_buffering_interval" {
  type    = number
  default = 300
}

variable "firehose_s3_buffering_size" {
  type    = number
  default = 128
}

variable "firehose_cloudwatch_logging_enabled" {
  type    = bool
  default = true
}

variable "firehose_s3_compression_format" {
  description = "Compression format for S3 output (e.g., GZIP, Snappy, ZIP)"
  type        = string
}

variable "firehose_s3_backup_mode" {
  description = "Backup mode for Firehose (e.g., Enabled, Disabled)"
  type        = string
}

variable "firehose_data_loading_option" {
  description = "Data loading option for Firehose (e.g., JSON, CSV)"
  type        = string
}

variable "firehose_log_retention_days" {
  description = "Number of days to retain CloudWatch log data"
  type        = number
}

variable "snowflake_role_config_enabled" {
  description = "Whether Snowflake role config is enabled"
  type        = bool
}

variable "snowflake_buffering_interval" {
  description = "Snowflake buffering interval in seconds"
  type        = number
}

variable "firehose_log_group_name" {
  description = "CloudWatch Log Group name for Firehose logging"
  type        = string
}
EOF

cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# Firehose Module
# ------------------------------------------------------------
module "firehose" {
  source = "../../modules/firehose"

  delivery_stream_name       = var.firehose_stream_name
  firehose_s3_bucket         = var.firehose_s3_bucket

  retry_duration_seconds     = var.firehose_retry_duration_seconds
  snowflake_account_url      = module.aws_shared_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_ACCOUNT_URL"]
  snowflake_database         = module.aws_shared_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_DATABASE"]
  snowflake_table            = module.aws_unique_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_TABLE"]
  snowflake_user             = module.aws_shared_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_USERNAME"]
  snowflake_private_key      = module.aws_shared_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_PRIVATE_KEY"]
  snowflake_role             = module.aws_shared_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_ROLE"]
  snowflake_schema           = module.aws_unique_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_SCHEMA"]
  snowflake_key_passphrase   = module.aws_shared_secrets.secret_json["\${var.environment}.snowflake.SNOWFLAKE_PRIVATE_PHRASE"]
  snowflake_role_enabled     = var.snowflake_role_enabled
  snowflake_buffering_interval = var.snowflake_buffering_interval
  snowflake_buffering_size   = var.snowflake_buffering_size
  snowflake_role_config_enabled = var.snowflake_role_config_enabled

  meta_data_column_name      = var.firehose_meta_data_column_name
  content_column_name        = var.firehose_content_column_name

  role_arn                   = var.firehose_role_arn

  s3_buffering_interval      = var.firehose_s3_buffering_interval
  s3_buffering_size          = var.firehose_s3_buffering_size
  s3_compression_format      = var.firehose_s3_compression_format
  s3_backup_mode             = var.firehose_s3_backup_mode

  cloudwatch_logging_enabled = var.firehose_cloudwatch_logging_enabled
  data_loading_option        = var.firehose_data_loading_option
  log_retention_days         = var.firehose_log_retention_days
  log_group_name             = var.firehose_log_group_name

  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}
EOF
fi


######################
# IAM
######################
if [[ " ${RESOURCES[@]} " =~ " iam " ]]; then

cat >> "$VARIABLES_FILE" <<EOF

# IAM variables
variable "iam_role_name" {
  type = string
}

variable "iam_assume_role_principals" {
  type    = list(string)
  default = ["lambda.amazonaws.com"]
}

variable "iam_policy_name" {
  type = string
}

variable "iam_policy_actions" {
  type = list(string)
}

variable "iam_policy_resources" {
  type = list(string)
}
EOF

cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# IAM Module
# ------------------------------------------------------------
module "iam_role" {
  source = "../../modules/iam"

  role_name                  = var.iam_role_name
  assume_role_principal_type = "Service"
  assume_role_principals     = var.iam_assume_role_principals

  policy_name       = var.iam_policy_name
  policy_actions    = var.iam_policy_actions
  policy_resources  = var.iam_policy_resources

  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}
EOF
fi


######################
# Secrets Manager
######################
cat >> "$VARIABLES_FILE" <<EOF

# Secrets Manager variables
variable "unique_secret_path" {
  description = "Project-specific unique secret path"
  type        = string
  default     = "\${var.company}/\${var.team}/pipeline/unique/\${var.project_name}/config"
}

variable "shared_secret_path" {
  description = "Shared secret path for all pipelines"
  type        = string
  default     = "\${var.company}/\${var.team}/pipeline/shared/flatconfig"
}
EOF

# Add modules to main.tf
cat >> "$MAIN_FILE" <<EOF

# ------------------------------------------------------------
# Secrets Manager Modules
# ------------------------------------------------------------
module "unique_secret" {
  source      = "../../modules/secretsmanager"
  secret_name = var.unique_secret_path
}

module "shared_secret" {
  source      = "../../modules/secretsmanager"
  secret_name = var.shared_secret_path
}
EOF

#############################################
# Copy import helper scripts into project
#############################################
echo "-----------------------------------------------------------------------------------------------------------"
SRC_SCRIPT_DIR="$ROOT_DIR/scripts"
DEST_SCRIPT_DIR="$PROJECT_PATH/scripts"
ENV_IMPORT_IDS_DIR="$DEST_SCRIPT_DIR/environments"

mkdir -p "$DEST_SCRIPT_DIR"
mkdir -p "$ENV_IMPORT_IDS_DIR"

# Copy import_ids.json if exists
if [[ -f "$SRC_SCRIPT_DIR/import_ids.json" ]]; then
  for ENV in dev test prod; do
    cp "$SRC_SCRIPT_DIR/import_ids.json" "$ENV_IMPORT_IDS_DIR/${ENV}_import_ids.json"
  done
  echo "Copied import_ids.json to $DEST_SCRIPT_DIR"
fi

# Copy run_imports.sh if exists
if [[ -f "$SRC_SCRIPT_DIR/run_imports.sh" ]]; then
  cp "$SRC_SCRIPT_DIR/run_imports.sh" "$DEST_SCRIPT_DIR/"
  chmod +x "$DEST_SCRIPT_DIR/run_imports.sh"
  echo "Copied run_imports.sh to $DEST_SCRIPT_DIR"
fi


#############################################
# Update GitHub Workflow Dropdown (robust)
#############################################
echo "-----------------------------------------------------------------------------------------------------------"
WORKFLOW_FILE="$ROOT_DIR/.github/workflows/terraform-deploy.yml"

if [[ -f "$WORKFLOW_FILE" ]]; then
  echo "Updating GitHub Actions terraform-deploy.yml project list..."

  # Check if project already exists
  if grep -qE "^[[:space:]]*-[[:space:]]*$PROJECT_NAME[[:space:]]*$" "$WORKFLOW_FILE"; then
    echo "'$PROJECT_NAME' already exists in dropdown."
  else
    TMP_FILE=$(mktemp)

    awk -v proj="$PROJECT_NAME" '
      BEGIN { in_options=0; inserted=0 }
      {
        print $0

        # Detect the "options:" line under project input
        if ($0 ~ /^[[:space:]]*options:/) {
          in_options=1
          next
        }

        # Insert new project right after "options:" line if not already inserted
        if (in_options && inserted==0) {
          match($0, /^[[:space:]]*/); indent=substr($0, 1, RLENGTH)
          # Move back a tab (2 spaces) to align under options:
          indent = substr(indent, 1, length(indent)-2)
          print indent "  - " proj
          inserted=1
          in_options=0
        }
      }
      END {
        if (inserted==0) {
          print "# FAILED TO AUTO-INSERT PROJECT '" proj "'" > "/dev/stderr"
        }
      }
    ' "$WORKFLOW_FILE" > "$TMP_FILE"

    mv "$TMP_FILE" "$WORKFLOW_FILE"
    echo "Added '$PROJECT_NAME' to terraform-deploy.yml dropdown."
  fi
else
  echo "GitHub workflow file not found: $WORKFLOW_FILE"
fi


#############################################
# Create environments folder and tfvars files
#############################################
ENVIRONMENTS_DIR="$PROJECT_PATH/environments"
mkdir -p "$ENVIRONMENTS_DIR"

# Read variables.tf and extract variable names and types
VARIABLES=$(awk '
  /^\s*variable / { 
    name = $2
    gsub(/["{}]/,"",name)
    getline
    type_line = $0
    type = "string"
    if (type_line ~ /type\s*=\s*string/) type="string"
    if (type_line ~ /type\s*=\s*number/) type="number"
    if (type_line ~ /type\s*=\s*bool/) type="bool"
    print name ":" type
  }
' "$VARIABLES_FILE")

for ENV in dev test prod; do
  ENV_DIR="$ENVIRONMENTS_DIR/$ENV"
  TFVARS_FILE="$ENV_DIR/$ENV.tfvars"

  # Create env directory
  mkdir -p "$ENV_DIR"

  # Set environment-specific values
  case "$ENV" in
    dev)
      ENV_REGION="us-east-2"
      ENV_ACCOUNT_ID=853641056903
      ENV_COMPANY="CKE"
      ENV_TEAM="integrations"
      LAMBDA_BRANCH="DEV"
      ;;
    test)
      ENV_REGION="us-east-2"
      ENV_ACCOUNT_ID=814214226142
      ENV_COMPANY="CKE"
      ENV_TEAM="integrations"
      LAMBDA_BRANCH="TEST"
      ;;
    prod)
      ENV_REGION="us-east-2"
      ENV_ACCOUNT_ID=903063718783
      ENV_COMPANY="CKE"
      ENV_TEAM="integrations"
      LAMBDA_BRANCH="PROD"
      ;;
  esac

  cat > "$TFVARS_FILE" <<EOF
# Environment-specific variables for $ENV

environment = "$ENV"
region = "$ENV_REGION"
account_id = $ENV_ACCOUNT_ID
company = "$ENV_COMPANY"
team = "$ENV_TEAM"
lambda_source_code_branch = "$LAMBDA_BRANCH"

tags = {
    Owner = "Corporate Applications"
    ProjectExpiration = "12/31/9999"
    CostCenter = "Corporate Applications"
    Environment = "$ENV"
    SupportPartner = "AWS"
    Function = "Compute"
    Team = "Integrations"
    CreatedBy = "Integrations-Centralized-Deployments"
}
EOF

  echo "" >> "$TFVARS_FILE"
  echo "# Terraform variables (fill in values below)" >> "$TFVARS_FILE"

  # Loop over all variables and add placeholder based on type
  while IFS=: read -r VAR TYPE; do
    # Skip env-specific variables already defined above
    if [[ "$VAR" =~ ^(environment|region|account_id|company|team|lambda_source_code_branch|tags)$ ]]; then
      continue
    fi

    # Set placeholder value based on type
    case "$TYPE" in
      string) VALUE="\"\"" ;;
      number) VALUE="0" ;;
      bool) VALUE="false" ;;
      *) VALUE="\"\"" ;;
    esac

    echo "$VAR = $VALUE" >> "$TFVARS_FILE"
  done <<< "$VARIABLES"

done

echo "Created environment tfvars files in $ENVIRONMENTS_DIR with placeholders for all variables"


################################
echo "-----------------------------------------------------------------------------------------------------------"
echo "Project successfully created!"
echo "Location: $PROJECT_PATH"
echo "Backend configs: $CONFIG_PATH"
echo "-----------------------------------------------------------------------------------------------------------"
echo "Next steps:"
echo ""
echo "  Follow the Readme to initialize backend, import resources and run terraform plan "
echo ""
################################
