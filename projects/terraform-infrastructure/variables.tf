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

# Secrets Manager variables
# variable "unique_secret_path" {
#   description = "Project-specific unique secret path"
#   type        = string
#   default     = "${var.company}/${var.team}/pipeline/unique/${var.project_name}/config"
# }

# variable "shared_secret_path" {
#   description = "Shared secret path for all pipelines"
#   type        = string
#   default     = "${var.company}/${var.team}/pipeline/shared/flatconfig"
# }

variable "dynamodb_hash_key_type" {
  type = string
}

variable "dynamodb_ttl_attribute" {
  type = string
}

variable "dynamodb_ttl_enabled" {
  type = string
}

variable "dynamodb_hash_key_terraform_lock" {
  type = string
}