# ------------------------------------------------------------
# IAM Module
#
# This module provisions a fully configured IAM Role with an optional
# inline policy. It is designed to be reusable across different
# services that need specific permissions and assume-role configurations.
#
# Naming Convention:
#   Uses name_suffix with common module
#   Auto-generates: {company}-{team}-{suffix}
#
# Resources included:
#     - IAM Role
#     - Inline IAM Role Policy
#
# Features:
#     - Configurable assume-role policy to allow trusted entities
#     - Inline policy attached to the role for fine-grained permissions
#     - Tags applied consistently for Project, ResourceType, and STAGE
#
# Usage:
#     - Specify name_suffix, policy_name, principal type, and allowed actions/resources
#       via module variables
#     - Assumes role policy document and inline policy are dynamically generated
#
# Notes:
#     - Inline policy is optional; the module can be extended to attach managed policies
#     - The assume_role_principals can include multiple services or accounts
#     - Tags ensure clear identification for auditing and cost allocation
# ------------------------------------------------------------

locals {
  # Generate role name using common module (IAM roles use company-team pattern)
  role_name = "${var.common.company_team}-${var.name_suffix}"
}

resource "aws_iam_role" "this" {
  name               = local.role_name
  assume_role_policy = data.aws_iam_policy_document.assume_role_policy.json
  tags = merge(var.common.standard_tags, {
    STAGE        = var.common.environment
    Project      = var.common.project_service
    ResourceType = "IAM Role"
  })
}

data "aws_iam_policy_document" "assume_role_policy" {
  version = "2012-10-17"

  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = var.assume_role_principal_type
      identifiers = var.assume_role_principals
    }
  }
}

resource "aws_iam_role_policy" "inline" {
  name   = var.policy_name
  role   = aws_iam_role.this.id
  policy = data.aws_iam_policy_document.inline_policy.json
}

data "aws_iam_policy_document" "inline_policy" {
  version = "2012-10-17"

  statement {
    effect    = "Allow"
    actions   = var.policy_actions
    resources = var.policy_resources
  }
}