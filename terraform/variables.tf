# ──────────────────────────────────────────────
# General
# ──────────────────────────────────────────────
variable "project_name" {
  description = "Project identifier used in resource naming"
  type        = string
  default     = "fintech-dr"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  default     = "prod"
}

# ──────────────────────────────────────────────
# Region Configuration
# ──────────────────────────────────────────────
variable "primary_region" {
  description = "AWS primary region for the active infrastructure"
  type        = string
  default     = "us-east-1"
}

variable "secondary_region" {
  description = "AWS secondary region for warm standby"
  type        = string
  default     = "us-west-2"
}

variable "tertiary_region" {
  description = "AWS tertiary region for additional redundancy"
  type        = string
  default     = "eu-west-1"
}

# ──────────────────────────────────────────────
# EKS Configuration
# ──────────────────────────────────────────────
variable "eks_cluster_version" {
  description = "Kubernetes version for EKS clusters"
  type        = string
  default     = "1.31"
}

variable "eks_node_instance_types" {
  description = "EC2 instance types for EKS managed node groups"
  type        = list(string)
  default     = ["m6i.xlarge", "m6i.2xlarge"]
}

variable "eks_node_desired_size" {
  description = "Desired number of nodes in each EKS cluster"
  type        = number
  default     = 3
}

variable "eks_node_min_size" {
  description = "Minimum number of nodes in each EKS cluster"
  type        = number
  default     = 2
}

variable "eks_node_max_size" {
  description = "Maximum number of nodes in each EKS cluster"
  type        = number
  default     = 10
}

# ──────────────────────────────────────────────
# Aurora Global Database
# ──────────────────────────────────────────────
variable "aurora_instance_class" {
  description = "Instance class for Aurora PostgreSQL"
  type        = string
  default     = "db.r6g.xlarge"
}

variable "aurora_primary_instance_count" {
  description = "Number of instances in the primary Aurora cluster"
  type        = number
  default     = 2
}

variable "aurora_replica_instance_count" {
  description = "Number of instances in each secondary Aurora cluster"
  type        = number
  default     = 1
}

variable "db_master_username" {
  description = "Master username for Aurora database"
  type        = string
  sensitive   = true
}

variable "db_master_password" {
  description = "Master password for Aurora database"
  type        = string
  sensitive   = true
}

# ──────────────────────────────────────────────
# DNS & Domain
# ──────────────────────────────────────────────
variable "domain_name" {
  description = "Root domain name for the application"
  type        = string
  default     = "fintech-dr.example.com"
}

variable "hosted_zone_id" {
  description = "Route53 hosted zone ID for the domain"
  type        = string
}

variable "acm_certificate_arn" {
  description = "ACM certificate ARN for CloudFront (must be in us-east-1)"
  type        = string
  default     = ""
}
