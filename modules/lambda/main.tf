# ------------------------------------------------------------
# Lambda Module
#
# This module provisions an AWS Lambda function with support for
# both ZIP-based and container-based deployments. It also includes
# an optional Python requirements Lambda layer.
#
# Naming Convention:
#   Uses name_suffix with common module
#   Auto-generates: {company}-{team}-{project_name}-{suffix}
#
# Features:
#     - Supports deployment via ZIP archive or container image
#     - Automatically builds ZIP file if deployment_type is "zip"
#     - Environment variables configurable per Lambda
#     - Attaches optional Lambda layers (e.g., Python requirements)
#     - Tags applied consistently for Project, ResourceType, and STAGE
#
# Resources included:
#     - Lambda Function (aws_lambda_function)
#     - Lambda Layer Version for Python dependencies (aws_lambda_layer_version)
#
# Usage:
#     - Set "deployment_type" variable to "zip" or "container"
#     - For ZIP deployment, provide "lambda_source_code_branch", "lambda_source_repo" and handler/runtime
#     - For container deployment, provide "image_uri"
#     - Set environment variables via "environment_variables" variable
#     - Layers are optional but can be specified in the module
#
# Notes:
#     - ZIP file is generated automatically
#     - Compatible runtimes for the Python layer are currently restricted to python3.11
#     - Tags ensure clear identification for auditing and cost allocation
# ------------------------------------------------------------

locals {
  # Generate function name using common module
  function_name = "${var.common.prefix}-${var.name_suffix}"

  lambda_zip_path = var.skip_lambda_archive_build ? "${path.module}/build/dummy.zip" : data.archive_file.lambda_zip[0].output_path
  lambda_zip_hash = var.skip_lambda_archive_build ? filebase64sha256("${path.module}/build/dummy.zip") : data.archive_file.lambda_zip[0].output_base64sha256
}

# ------------------------------------------------------------
# Clone Lambda source code from another repo
# ------------------------------------------------------------
resource "null_resource" "clone_lambda" {
  provisioner "local-exec" {
    environment = {
      GITHUB_TOKEN = var.github_token
    }

    command = <<EOT
      set -e

      CLONE_DIR="${path.module}/.tmp/${local.function_name}"

      rm -rf "$CLONE_DIR"
      git clone --branch ${var.lambda_source_code_branch} \
        https://$GITHUB_TOKEN@github.com/CKERestaurants/${var.lambda_source_repo}.git \
        "$CLONE_DIR"

      echo "--- Repo Contents ---"
      ls -R "$CLONE_DIR"

      if [ ! -d "$CLONE_DIR/${var.lambda_source_code_path}" ]; then
        echo "ERROR: ${var.lambda_source_code_path} not found in cloned repo"
        exit 1
      fi
    EOT
  }

  triggers = {
    repo_url = var.lambda_source_repo
    branch   = var.lambda_source_code_branch
    force    = timestamp()
  }
}

# ------------------------------------------------------------
# Archive Lambda function ZIP
# ------------------------------------------------------------
data "archive_file" "lambda_zip" {
  count      = var.skip_lambda_archive_build ? 0 : 1
  depends_on = [null_resource.clone_lambda]

  type        = "zip"
  source_dir  = "${path.module}/.tmp/${local.function_name}/${var.lambda_source_code_path}"
  output_path = "${path.module}/.tmp/${local.function_name}.zip"
}

# ------------------------------------------------------------
# Build Python requirements layer
# ------------------------------------------------------------
resource "null_resource" "build_python_layer" {
  depends_on = [null_resource.clone_lambda]

  triggers = {
    always_run = timestamp()
  }

  provisioner "local-exec" {
    command = <<EOT
      set -xe

      echo "Using module path: ${path.module}"

      # Verify requirements file exists
      if [ ! -f "${path.module}/.tmp/${local.function_name}/${var.lambda_requirments_source_code_path}/requirements.txt" ]; then
        echo "No requirements.txt found — skipping build"
        exit 0
      fi

      # Make sure pip, python, and zip are available
      command -v python3 || (echo "Python3 not found" && exit 1)
      command -v pip3 || (echo "pip3 not found" && exit 1)
      command -v zip || (echo "zip not found" && exit 1)

      # Create target folder
      mkdir -p ${path.module}/layers/python

      # Install requirements
      pip3 install --upgrade pip
      pip3 install -r ${path.module}/.tmp/${local.function_name}/${var.lambda_requirments_source_code_path}/requirements.txt \
        -t ${path.module}/layers/python

      # Create ZIP
      cd ${path.module}/layers
      zip -r python_requirements.zip python
    EOT
  }
}

# ------------------------------------------------------------
# Lambda Python Layer
# ------------------------------------------------------------
resource "aws_lambda_layer_version" "python_requirements_layer" {

  depends_on = [null_resource.build_python_layer]

  layer_name          = "${var.common.project_service}-${var.common.environment}-python-requirements"
  compatible_runtimes = [var.runtime]
  filename            = "${path.module}/layers/python_requirements.zip"
  description         = "Python requirements generated by Terraform"
  lifecycle {
    prevent_destroy = true
  }
}

# ------------------------------------------------------------
# Lambda Function
# ------------------------------------------------------------
resource "aws_lambda_function" "lambda" {

  depends_on    = [null_resource.build_python_layer]
  function_name = local.function_name
  role          = var.role_arn
  description   = var.description

  handler = var.handler
  runtime = var.runtime

  timeout     = var.timeout
  memory_size = var.memory_size

  # ZIP deployment
  filename         = local.lambda_zip_path
  source_code_hash = local.lambda_zip_hash

  environment {
    variables = var.environment_variables
  }

  layers = [
    aws_lambda_layer_version.python_requirements_layer.arn
  ]

  lifecycle {
    prevent_destroy = true
  }

  tags = merge(var.common.standard_tags, {
    STAGE        = var.common.environment
    Project      = var.common.project_service
    ResourceType = "Lambda function"
  })
}