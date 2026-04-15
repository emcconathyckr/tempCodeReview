# Global variables
variable "company" {
  type = string
}

variable "team" {
  type = string
}

variable "project_name" {
  description = "Project name"
  type        = string
}

variable "environment" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}

# API Gateway variables
variable "apigw_stage_name" {
  description = "Stage name for the JAMS API Gateway (dev / test / prod)"
  type        = string
}

# DynamoDB variables
variable "dynamodb_hash_key" {
  type    = string
  default = "jobId"
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-2"
}

variable "ecs_ingress_rules" {
  description = "Optional ingress rules for ECS tasks security group"
  type = list(object({
    from_port   = number
    to_port     = number
    protocol    = string
    cidr_blocks = list(string)
    description = optional(string)
  }))
  default = []
}
