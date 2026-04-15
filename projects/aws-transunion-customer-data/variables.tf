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

variable "account_id" {
  type = number
}

variable "iam_assume_role_principals" {
  type    = list(string)
  default = ["lambda.amazonaws.com"]
}

variable "s3_bucket_name" {
  type = string
}

# lambda vars
variable "lambda_memory_size" {
  type = string
}

variable "lambda_source_repo" {
  type = string
}

variable "lambda_source_code_branch" {
  type = string
}

variable "skip_lambda_archive_build" {
  type = string
}

variable "destination_s3_reporting_bucket" {
  type = string
}


variable "iam_storage_integration_sf_role_arn" {
  type = string
}

variable "iam_storage_integration_external_id" {
  type = string
}
