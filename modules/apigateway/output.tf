# ------------------------------------------------------------
# OUTPUTS so project can attach custom methods
# ------------------------------------------------------------
output "rest_api_id" {
  value = aws_api_gateway_rest_api.this.id
}

output "root_resource_id" {
  value = aws_api_gateway_rest_api.this.root_resource_id
}

output "jams_resource_id" {
  value = var.enable_default_methods ? aws_api_gateway_resource.jams[0].id : null
}
