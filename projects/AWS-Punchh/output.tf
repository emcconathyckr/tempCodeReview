output "rest_api_id" {
  description = "The ID of the API Gateway REST API"
  value       = aws_api_gateway_rest_api.this.id
}

output "root_resource_id" {
  description = "The root resource ID of the REST API"
  value       = aws_api_gateway_rest_api.this.root_resource_id
}

output "deployment_id" {
  description = "ID of the API Gateway deployment"
  value       = aws_api_gateway_deployment.deploy.id
}

output "stage_name" {
  description = "The API Gateway stage name"
  value       = aws_api_gateway_stage.stage.stage_name
}

output "base_invoke_url" {
  description = "Base invoke URL for the API Gateway"
  value       = aws_api_gateway_stage.stage.invoke_url
}

# output "custom_domain_name" {
#   description = "The API Gateway custom domain name"
#   value       = aws_api_gateway_domain_name.this.domain_name
# }

# output "base_path_mapping_id" {
#   description = "Base path mapping ID"
#   value       = aws_api_gateway_base_path_mapping.this.id
# }

# output "regional_domain_name" {
#   description = "The regional domain name for the custom domain"
#   value       = try(aws_api_gateway_domain_name.this.regional_domain_name, null)
# }

# output "regional_zone_id" {
#   description = "The hosted zone ID used for the Route53 alias record"
#   value       = try(aws_api_gateway_domain_name.this.regional_zone_id, null)
# }

# output "dns_record_name" {
#   description = "The DNS record created in Route53"
#   value       = try(aws_route53_record.api_dns_record.name, null)
# }
