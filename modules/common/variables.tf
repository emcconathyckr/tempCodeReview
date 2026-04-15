# Common Module - Centralizes shared variables and configurations
# Reduces boilerplate across projects

variable "company" {
  description = "Company identifier (e.g., CKE)"
  type        = string

  validation {
    condition     = length(var.company) > 0 && can(regex("^[a-zA-Z0-9-]+$", var.company))
    error_message = "Company must be a non-empty alphanumeric string with optional hyphens."
  }
}

variable "team" {
  description = "Team identifier (e.g., integrations)"
  type        = string

  validation {
    condition     = length(var.team) > 0 && can(regex("^[a-zA-Z0-9-]+$", var.team))
    error_message = "Team must be a non-empty alphanumeric string with optional hyphens."
  }
}

variable "project_name" {
  description = "Project name (e.g., awspunchh)"
  type        = string

  validation {
    condition     = length(var.project_name) > 0 && can(regex("^[a-zA-Z0-9-]+$", var.project_name))
    error_message = "Project name must be a non-empty alphanumeric string with optional hyphens."
  }
}

variable "environment" {
  description = "Environment (dev, test, prod)"
  type        = string

  validation {
    condition     = contains(["dev", "test", "prod"], var.environment)
    error_message = "Environment must be one of: dev, test, prod."
  }
}

variable "tags" {
  description = "Additional tags to merge with standard tags"
  type        = map(string)
  default     = {}
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-2"

  validation {
    condition     = can(regex("^[a-z]{2}-[a-z]+-[0-9]{1}$", var.aws_region))
    error_message = "AWS region must be a valid region format (e.g., us-east-2)."
  }
}
