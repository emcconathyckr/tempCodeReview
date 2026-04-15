# Naming pattern support - uses name_suffix with common module
variable "name_suffix" {
  description = "Suffix for auto-generated function name: {company}-{team}-{project_name}-{suffix}"
  type        = string
}

# Common module support for simplified configuration
variable "common" {
  type = object({
    project_service = string
    standard_tags   = map(string)
    prefix          = string
    environment     = string
  })
  description = "Common module reference for simplified configuration"
}

variable "description" {
  default = ""
}

variable "handler" {}

variable "runtime" {
  default = "python3.10"
}

variable "timeout" {
  type = number
}

variable "memory_size" {
  type = number
}

variable "environment_variables" {
  default = {}
}

variable "layers" {
  default = []
}

variable "deployment_type" {
  type    = string
  default = "zip"
  validation {
    condition     = var.deployment_type == "zip" || var.deployment_type == "container"
    error_message = "deployment_type must be 'zip' or 'container'"
  }
}

variable "image_uri" {
  type    = string
  default = null
}

variable "source_dir" {
  type = string
}

variable "role_arn" {
  type = string
}

variable "lambda_source_repo" {
  type    = string
  default = null
}

variable "lambda_source_code_branch" {
  type    = string
  default = null
}

variable "lambda_source_code_path" {
  type = string
}

variable "lambda_requirments_source_code_path" {
  type = string
}

variable "github_token" {
  type = string
}

variable "skip_lambda_archive_build" {
  type    = bool
  default = false
}