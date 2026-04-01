# ──────────────────────────────────────────────
# VPC Outputs
# ──────────────────────────────────────────────
output "primary_vpc_id" {
  description = "VPC ID in the primary region"
  value       = module.vpc_primary.vpc_id
}

output "secondary_vpc_id" {
  description = "VPC ID in the secondary region"
  value       = module.vpc_secondary.vpc_id
}

output "tertiary_vpc_id" {
  description = "VPC ID in the tertiary region"
  value       = module.vpc_tertiary.vpc_id
}

# ──────────────────────────────────────────────
# EKS Outputs
# ──────────────────────────────────────────────
output "primary_eks_cluster_endpoint" {
  description = "EKS cluster API endpoint in primary region"
  value       = module.eks_primary.cluster_endpoint
}

output "secondary_eks_cluster_endpoint" {
  description = "EKS cluster API endpoint in secondary region"
  value       = module.eks_secondary.cluster_endpoint
}

output "tertiary_eks_cluster_endpoint" {
  description = "EKS cluster API endpoint in tertiary region"
  value       = module.eks_tertiary.cluster_endpoint
}

output "primary_eks_cluster_name" {
  description = "EKS cluster name in primary region"
  value       = module.eks_primary.cluster_name
}

# ──────────────────────────────────────────────
# Aurora Outputs
# ──────────────────────────────────────────────
output "aurora_global_cluster_id" {
  description = "Aurora Global Database cluster identifier"
  value       = module.aurora_global.global_cluster_id
}

output "aurora_primary_endpoint" {
  description = "Aurora primary cluster writer endpoint"
  value       = module.aurora_global.primary_endpoint
}

output "aurora_primary_reader_endpoint" {
  description = "Aurora primary cluster reader endpoint"
  value       = module.aurora_global.primary_reader_endpoint
}

output "aurora_secondary_endpoint" {
  description = "Aurora secondary cluster endpoint (read-only until promoted)"
  value       = module.aurora_global.secondary_endpoint
}

# ──────────────────────────────────────────────
# DNS & CloudFront
# ──────────────────────────────────────────────
output "api_endpoint" {
  description = "API endpoint with Route53 failover DNS"
  value       = "https://api.${var.domain_name}"
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution ID"
  value       = module.cloudfront.distribution_id
}

output "cloudfront_domain_name" {
  description = "CloudFront domain name"
  value       = module.cloudfront.domain_name
}

# ──────────────────────────────────────────────
# DR
# ──────────────────────────────────────────────
output "failover_lambda_arn" {
  description = "ARN of the automated failover Lambda function"
  value       = module.failover_lambda.lambda_arn
}

output "failover_sns_topic_arn" {
  description = "SNS topic ARN for failover notifications"
  value       = module.dns_failover.sns_alarm_topic_arn
}
