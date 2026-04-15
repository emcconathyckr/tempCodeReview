# ------------------------------------------------------------
# Project: AWS-TransUnion-Customer-Data
# Customer data integration with TransUnion
# ------------------------------------------------------------

module "common" {
  source = "../../modules/common"

  company      = var.company
  team         = var.team
  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}

locals {
  cross_account_role_arn = "arn:aws:iam::${var.account_id}:role/${module.shared_secret.secret_json["${var.environment}.crossroleaccount.NAME"]}"
}

# ------------------------------------------------------------
# S3 bucket
# ------------------------------------------------------------
resource "aws_s3_bucket" "bucket" {
  bucket = var.s3_bucket_name
  tags = merge(module.common.standard_tags, {
    Function     = "Storage"
    ResourceType = "S3Bucket"
  })
}

# ------------------------------------------------------------
# S3 bucket policy
# ------------------------------------------------------------
data "aws_iam_policy_document" "bucket_policy" {

  # Bucket-level access
  statement {
    sid    = "AllowTransUnionBucketAccess"
    effect = "Allow"

    principals {
      type = "AWS"
      identifiers = [
        "arn:aws:iam::251806303670:role/EC2INSTANCES-oneid-data-prod",
        "arn:aws:iam::251806303670:role/aws-oneid-delivery-prod",
        "arn:aws:iam::251806303670:user/CDI"
      ]
    }

    actions = [
      "s3:GetBucketLocation",
      "s3:ListBucket"
    ]

    resources = [
      "arn:aws:s3:::${var.s3_bucket_name}"
    ]
  }

  #Allow GET-related permissions on the TO path
  statement {
    sid    = "AllowTransUnionGetFromToPath"
    effect = "Allow"

    principals {
      type = "AWS"
      identifiers = [
        "arn:aws:iam::251806303670:role/EC2INSTANCES-oneid-data-prod",
        "arn:aws:iam::251806303670:role/aws-oneid-delivery-prod",
        "arn:aws:iam::251806303670:user/CDI"
      ]
    }

    actions = [
      "s3:DeleteObject",
      "s3:GetObject",
      "s3:GetObjectAcl",
      "s3:GetObjectAttributes",
      "s3:GetObjectVersion",
      "s3:GetObjectVersionAttributes"
    ]

    resources = [
      "arn:aws:s3:::${var.s3_bucket_name}/transunion/to/customer_data_submission/*"
    ]
  }

  # Allow PUT/DELETE + GET permissions on the FROM path
  statement {
    sid    = "AllowTransUnionPutIntoFromPath"
    effect = "Allow"

    principals {
      type = "AWS"
      identifiers = [
        "arn:aws:iam::251806303670:role/EC2INSTANCES-oneid-data-prod",
        "arn:aws:iam::251806303670:role/aws-oneid-delivery-prod",
        "arn:aws:iam::251806303670:user/CDI"
      ]
    }

    actions = [
      "s3:PutObject",
      "s3:GetObject",
      "s3:GetObjectAcl",
      "s3:GetObjectAttributes",
      "s3:GetObjectVersion",
      "s3:GetObjectVersionAttributes"
    ]

    resources = [
      "arn:aws:s3:::${var.s3_bucket_name}/transunion/from/customer_demographics/*"
    ]
  }
}

# ------------------------------------------------------------
# IAM Role for Snowflake S3 Integration
# ------------------------------------------------------------
resource "aws_iam_role" "storage_assume_role" {
  name = "${module.common.company_team}-transunion-snowflake-s3-integration-role"
  tags = module.common.standard_tags

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          AWS = var.iam_storage_integration_sf_role_arn
        }
        Action = "sts:AssumeRole"
        Condition = {
          StringEquals = {
            "sts:ExternalId" = var.iam_storage_integration_external_id
          }
        }
      }
    ]
  })
}

# ------------------------------------------------------------
# IAM Policy for Snowflake S3 Access
# ------------------------------------------------------------
resource "aws_iam_policy" "storage_bucket_access" {
  name        = "${module.common.company_team}-transunion-snowflake-s3-bucket-access"
  description = "Allow Snowflake integration role to access TransUnion S3 bucket"
  tags        = module.common.standard_tags

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject"
        ]
        Resource = "arn:aws:s3:::${var.s3_bucket_name}/*"
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket"
        ]
        Resource = "arn:aws:s3:::${var.s3_bucket_name}"
      }
    ]
  })
}

# ------------------------------------------------------------
# Attach policy to sf integration role
# ------------------------------------------------------------
resource "aws_iam_role_policy_attachment" "attach_storage_bucket_access" {
  role       = aws_iam_role.storage_assume_role.name
  policy_arn = aws_iam_policy.storage_bucket_access.arn
}

# ------------------------------------------------------------
# Attach bucket policy
# ------------------------------------------------------------
resource "aws_s3_bucket_policy" "this" {
  bucket = aws_s3_bucket.bucket.id
  policy = data.aws_iam_policy_document.bucket_policy.json
}

# ------------------------------------------------------------
# Lambda Function 
# ------------------------------------------------------------
module "lambda" {
  source = "../../modules/lambda"

  name_suffix                         = "transunion-data-mover"
  description                         = "Move TransUnion Customer Data to ckereportingdata S3 Bucket"
  handler                             = "move_transunion_data_to_ckereportingdata.lambda_handler"
  runtime                             = "python3.11"
  memory_size                         = var.lambda_memory_size
  role_arn                            = local.cross_account_role_arn
  timeout                             = 900
  lambda_source_repo                  = var.lambda_source_repo
  lambda_source_code_branch           = var.lambda_source_code_branch
  lambda_source_code_path             = "src"
  lambda_requirments_source_code_path = "src"
  deployment_type                     = "zip"
  skip_lambda_archive_build           = var.skip_lambda_archive_build
  common                              = module.common

  github_token = module.shared_secret.secret_json["${var.environment}.github.GITHUB_OAUTH_TOKEN"]

  source_dir = "${path.root}/src/lambda/"

  environment_variables = {
    LOGLEVEL                  = "INFO"
    DEPLOY_ENV                = var.environment
    PROJECT_NAME              = var.project_name
    S3_DESTINATION_BUCKETNAME = var.destination_s3_reporting_bucket
  }
}

# ------------------------------------------------------------
# Lambda permission to allow s3
# ------------------------------------------------------------
resource "aws_lambda_permission" "allow_s3" {
  statement_id  = "AllowS3Invoke"
  action        = "lambda:InvokeFunction"
  function_name = module.lambda.lambda_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.bucket.arn
}

resource "aws_s3_bucket_notification" "this" {
  bucket = aws_s3_bucket.bucket.id

  lambda_function {
    lambda_function_arn = module.lambda.lambda_arn
    events              = ["s3:ObjectCreated:*"]

    # OPTIONAL filters (highly recommended)
    filter_prefix = "transunion/"
  }

  depends_on = [
    aws_lambda_permission.allow_s3
  ]
}

# ------------------------------------------------------------
# Secrets Manager Module
# ------------------------------------------------------------
module "shared_secret" {
  source      = "../../modules/secretsmanager"
  secret_name = "${var.company}/${var.team}/pipeline/shared/flatconfig"
}