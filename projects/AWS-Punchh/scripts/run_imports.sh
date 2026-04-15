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

# Read values using jq
rest_api_id=$(jq -r '.rest_api_id' $CONFIG_FILE)
event_resource_id=$(jq -r '.event_resource_id' $CONFIG_FILE)
post_method_id=$(jq -r '.post_method_id' $CONFIG_FILE)
authorizer_id=$(jq -r '.authorizer_id' $CONFIG_FILE)
layer_version_arn=$(jq -r '.layer_version_arn' $CONFIG_FILE)
api_key_id=$(jq -r '.api_key_id' $CONFIG_FILE)
usage_plan_id=$(jq -r '.usage_plan_id' $CONFIG_FILE)
role_apigw_eventbridge=$(jq -r '.role_apigw_eventbridge' $CONFIG_FILE)
role_firehose_eventbridge=$(jq -r '.role_firehose_eventbridge' $CONFIG_FILE)
firehose_arn=$(jq -r '.firehose_arn' $CONFIG_FILE)
cw_log_group=$(jq -r '.cw_log_group' $CONFIG_FILE)
eventbridge_bus=$(jq -r '.eventbridge_bus' $CONFIG_FILE)
eventbridge_rule=$(jq -r '.eventbridge_rule' $CONFIG_FILE)
dynamodb_table_name=$(jq -r '.dynamodb_table_name' $CONFIG_FILE)
apigw_log_group_name=$(jq -r '.apigw_log_group_name' $CONFIG_FILE)
lambda_function_name=$(jq -r '.lambda_function_name' $CONFIG_FILE)
lambda_permission_name=$(jq -r '.lambda_permission_name' $CONFIG_FILE)
apigw_policy_name=$(jq -r '.apigw_policy_name' $CONFIG_FILE)
firehose_eventbridge_policy_name=$(jq -r '.firehose_eventbridge_policy_name' $CONFIG_FILE)
firehose_s3_bucket=$(jq -r '.firehose_s3_bucket' $CONFIG_FILE)
firehose_log_group_name=$(jq -r '.firehose_log_group_name' $CONFIG_FILE)
environment=$(jq -r '.environment' $CONFIG_FILE)
apigw_deployment_id=$(jq -r '.apigw_deployment_id' $CONFIG_FILE)
eventbridge_rule_target_id=$(jq -r '.eventbridge_rule_target_id' $CONFIG_FILE)

# echo "=== Importing Lambda Layer ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.lambda.aws_lambda_layer_version.python_requirements_layer" "$layer_version_arn"

# echo "=== Importing Lambda Authorizer Function ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.lambda.aws_lambda_function.lambda" "$lambda_function_name"

# echo "=== Importing API Gateway Rest API ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_rest_api.this" "$rest_api_id"

# echo "=== Importing /event Resource ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_resource.event" "$rest_api_id/$event_resource_id"

# echo "=== Importing POST Method ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_method.punchh_event_post" "$rest_api_id/$event_resource_id/POST"

# echo "=== Importing POST Integration ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_integration.punchh_event_post" "$rest_api_id/$event_resource_id/POST"

# echo "=== Importing Authorizer ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_authorizer.lambda_authorizer" "$rest_api_id/$authorizer_id"

# echo "=== Importing IAM Roles ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.apigw_to_eventbridge_role.aws_iam_role.this" "$role_apigw_eventbridge"
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.firehose_eventbridge_role.aws_iam_role.this" "$role_firehose_eventbridge"

# echo "=== Importing Firehose Delivery Stream ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.firehose_delivery_stream.aws_kinesis_firehose_delivery_stream.firehose_to_snowflake" "$firehose_arn"

# echo "=== Importing EventBridge Bus ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.eventbridge.aws_cloudwatch_event_bus.bus" "$eventbridge_bus"

# echo "=== Importing EventBridge Rule ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.eventbridge.aws_cloudwatch_event_rule.rule" "$eventbridge_rule"

# echo "=== Importing DynamoDB Table ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.dynamodb.aws_dynamodb_table.this" "$dynamodb_table_name"

# echo "=== Importing APIGW Log Group ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_cloudwatch_log_group.api_logs" "$apigw_log_group_name"

# echo "=== Importing Lambda Permission ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_lambda_permission.punchh_lambda_invoke" "$lambda_function_name/$lambda_permission_name"

# echo "=== Importing IAM Inline Policy ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.apigw_to_eventbridge_role.aws_iam_role_policy.inline" "$role_apigw_eventbridge:$apigw_policy_name"

# echo "=== Importing IAM Inline Policy ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.firehose_eventbridge_role.aws_iam_role_policy.inline" "$role_firehose_eventbridge:$firehose_eventbridge_policy_name"

# echo "=== Importing S3 Bucket ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.firehose_delivery_stream.aws_s3_bucket.bucket" "$firehose_s3_bucket"

# echo "=== Importing Cloudwatch Log Group ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.firehose_delivery_stream.aws_cloudwatch_log_group.firehose_log_group" "$firehose_log_group_name"

# echo "=== Importing APIGW Stage ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_stage.stage" "$rest_api_id/$environment"

# echo "=== Importing APIGW Method Settings ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_method_settings.all" "$rest_api_id/$environment/*/*"

# echo "=== Importing APIGW Method Response ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_method_response.post_200" "$rest_api_id/$event_resource_id/POST/200"

# echo "=== Importing APIGW Method Response ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_method_response.post_400" "$rest_api_id/$event_resource_id/POST/400"

# echo "=== Importing APIGW Method Integration ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_integration_response.post_200_integration" "$rest_api_id/$event_resource_id/POST/200"

# echo "=== Importing APIGW Method Integration ==="
# terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_integration_response.post_400_integration" "$rest_api_id/$event_resource_id/POST/400"

echo "=== Importing APIGW Deployment==="
terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "aws_api_gateway_deployment.deploy" "$rest_api_id/$apigw_deployment_id"

echo "=== Importing Eventbridge Target==="
terraform import -var-file="./environments/$environment/${ENVIRONMENT}.tfvars" "module.eventbridge.aws_cloudwatch_event_target.target" "$eventbridge_rule/$eventbridge_rule_target_id"

echo "=== ALL IMPORTS COMPLETE ==="
