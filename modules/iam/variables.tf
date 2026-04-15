# Naming pattern support - uses name_suffix with common module
variable "name_suffix" {
  description = "Suffix for auto-generated role name: {company}-{team}-{suffix}"
  type        = string
}

# Common module support for simplified configuration
variable "common" {
  type = object({
    project_service = string
    standard_tags   = map(string)
    prefix          = string
    company_team    = string
    environment     = string
  })
  description = "Common module reference for simplified configuration"
}

variable "assume_role_principal_type" {
  type        = string
  description = "Example: Service, AWS, Federated"
}

variable "assume_role_principals" {
  type = list(string)
}

variable "policy_name" {
  type = string
}

variable "policy_actions" {
  type = list(string)
}

variable "policy_resources" {
  type = list(string)
}

