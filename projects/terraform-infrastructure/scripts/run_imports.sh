#!/bin/bash
set -e

# Usage check
if [ -z "$1" ]; then
  echo "Usage: $0 <environment>"
  echo "Example: $0 dev"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENVIRONMENT="$1"
CONFIG_FILE="$SCRIPT_DIR/environments/${ENVIRONMENT}_import_ids.json"


# Validate config file exists
if [ ! -f "$CONFIG_FILE" ]; then
  echo "Error: Config file not found: $CONFIG_FILE"
  exit 1
fi

echo "Using environment: $ENVIRONMENT"
echo "Using config file: $CONFIG_FILE"

# echo "=== Importing DynamoDB Table ==="
# terraform import -var-file="./environments/$ENVIRONMENT/$ENVIRONMENT.tfvars" "aws_dynamodb_table.this" "terraform-locks"

# echo "=== Importing S3 Bucket ==="
# terraform import -var-file="./environments/$ENVIRONMENT/$ENVIRONMENT.tfvars" "aws_s3_bucket.bucket" "cke-integrations-terraform-state"

# echo "=== Importing Parameter Store ==="
# terraform import -var-file="./environments/$ENVIRONMENT/$ENVIRONMENT.tfvars" "aws_ssm_parameter.deployment_state" "/deployments/terraform-infrastructure/prod"

# echo "=== Importing DynamoDB Table ==="
# terraform import -var-file="./environments/$ENVIRONMENT/$ENVIRONMENT.tfvars" "aws_dynamodb_table.deployment_table" "cke-integrations-deployment-history"

echo "=== ALL IMPORTS COMPLETE ==="
