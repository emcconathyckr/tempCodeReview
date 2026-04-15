# Naming pattern support - uses name_suffix with common module
variable "name_suffix" {
  description = "Suffix for auto-generated table name: {company}-{team}-{project_name}-pipeline-{suffix}"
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

variable "hash_key" {
  type        = string
  description = "Hash (partition) key name"
}

variable "hash_key_type" {
  type        = string
  default     = "S"
  description = "Attribute type for hash key (S, N, B)"
}

variable "ttl_attribute" {
  type        = string
  default     = "expiresAt"
  description = "Name of the TTL column"
}

variable "ttl_enabled" {
  type    = bool
  default = true
}

variable "read_capacity" {
  type    = number
  default = 5
}

variable "write_capacity" {
  type    = number
  default = 5
}

