# ------------------------------------------------------------
# Secrets Manager Module
#
# This module provides a reusable way to retrieve and decode
# secrets stored in AWS Secrets Manager.
#
# Features:
#     - Retrieves a secret by name from AWS Secrets Manager
#     - Retrieves the latest version of the secret
#     - Decodes the secret string as JSON
#     - Marks output as sensitive to prevent accidental exposure
#
# Resources included:
#     - aws_secretsmanager_secret (data source)
#     - aws_secretsmanager_secret_version (data source)
#
# Outputs:
#     - secret_json: Decoded JSON object of the secret's value
#       (marked as sensitive)
#
# Usage:
#     - Provide "secret_name" variable to specify the target secret
#     - The module handles retrieving and decoding the secret automatically
#     - Use "secret_json" output to access the secret values in other modules
#
# Notes:
#     - This module does not create or modify secrets; it only reads them
#     - JSON secrets are expected for decoding via jsondecode()
# ------------------------------------------------------------



# ------------------------------------------------------------
# Secret Name
# ------------------------------------------------------------
data "aws_secretsmanager_secret" "secret" {
  name = var.secret_name
}

# ------------------------------------------------------------
# Secret Version
# ------------------------------------------------------------
data "aws_secretsmanager_secret_version" "secret_version" {
  secret_id = data.aws_secretsmanager_secret.secret.id
}

# ------------------------------------------------------------
# Secret Value Output
# ------------------------------------------------------------
output "secret_json" {
  value     = jsondecode(data.aws_secretsmanager_secret_version.secret_version.secret_string)
  sensitive = true
}