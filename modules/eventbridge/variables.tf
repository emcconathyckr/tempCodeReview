
variable "event_bus_name" {
  type = string
}

variable "event_bus_rule_name" {
  type = string
}

variable "event_rule_source" {
  type = string
}

variable "tags" {
  type = map(string)
}

variable "environment" {
  type = string
}

variable "project_name" {
  type = string
}

variable "firehose_role_arn" {
  type = string
}

variable "delivery_stream_arn" {
  type = string
}

variable "event_rule_target_id" {
  type = string
}
