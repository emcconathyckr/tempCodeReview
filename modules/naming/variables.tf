# Naming Module - Generates consistent resource names
# Pattern: {company}-{team}-{project_name}-{suffix}

variable "company" {
  description = "Company identifier (e.g., CKE)"
  type        = string
}

variable "team" {
  description = "Team identifier (e.g., integrations)"
  type        = string
}

variable "project_name" {
  description = "Project name (e.g., awspunchh)"
  type        = string
}

variable "environment" {
  description = "Environment (dev, test, prod)"
  type        = string
}

variable "suffix" {
  description = "Resource-specific suffix (e.g., 'authorizer', 'jobstatus')"
  type        = string
}