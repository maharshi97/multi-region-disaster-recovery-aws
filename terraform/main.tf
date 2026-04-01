terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.82"
    }
  }
}

# Primary region provider
provider "aws" {
  region = var.primary_region
  alias  = "primary"

  default_tags {
    tags = {
      Project     = "fintech-multi-region-dr"
      ManagedBy   = "terraform"
      Environment = var.environment
      Owner       = "maharshi-pathak"
    }
  }
}

# Secondary region provider
provider "aws" {
  region = var.secondary_region
  alias  = "secondary"

  default_tags {
    tags = {
      Project     = "fintech-multi-region-dr"
      ManagedBy   = "terraform"
      Environment = var.environment
      Owner       = "maharshi-pathak"
    }
  }
}

# Tertiary region provider
provider "aws" {
  region = var.tertiary_region
  alias  = "tertiary"

  default_tags {
    tags = {
      Project     = "fintech-multi-region-dr"
      ManagedBy   = "terraform"
      Environment = var.environment
      Owner       = "maharshi-pathak"
    }
  }
}

# ──────────────────────────────────────────────
# Primary Region Infrastructure
# ──────────────────────────────────────────────
module "vpc_primary" {
  source = "./modules/vpc"
  providers = {
    aws = aws.primary
  }

  environment      = var.environment
  region           = var.primary_region
  vpc_cidr         = "10.0.0.0/16"
  azs              = ["${var.primary_region}a", "${var.primary_region}b", "${var.primary_region}c"]
  private_subnets  = ["10.0.1.0/24", "10.0.2.0/24", "10.0.3.0/24"]
  public_subnets   = ["10.0.101.0/24", "10.0.102.0/24", "10.0.103.0/24"]
  database_subnets = ["10.0.201.0/24", "10.0.202.0/24", "10.0.203.0/24"]
}

module "eks_primary" {
  source = "./modules/eks"
  providers = {
    aws = aws.primary
  }

  environment        = var.environment
  region             = var.primary_region
  cluster_name       = "${var.project_name}-${var.primary_region}"
  cluster_version    = var.eks_cluster_version
  vpc_id             = module.vpc_primary.vpc_id
  private_subnet_ids = module.vpc_primary.private_subnet_ids
  node_instance_types = var.eks_node_instance_types
  node_desired_size  = var.eks_node_desired_size
  node_min_size      = var.eks_node_min_size
  node_max_size      = var.eks_node_max_size
}

# ──────────────────────────────────────────────
# Secondary Region Infrastructure
# ──────────────────────────────────────────────
module "vpc_secondary" {
  source = "./modules/vpc"
  providers = {
    aws = aws.secondary
  }

  environment      = var.environment
  region           = var.secondary_region
  vpc_cidr         = "10.1.0.0/16"
  azs              = ["${var.secondary_region}a", "${var.secondary_region}b", "${var.secondary_region}c"]
  private_subnets  = ["10.1.1.0/24", "10.1.2.0/24", "10.1.3.0/24"]
  public_subnets   = ["10.1.101.0/24", "10.1.102.0/24", "10.1.103.0/24"]
  database_subnets = ["10.1.201.0/24", "10.1.202.0/24", "10.1.203.0/24"]
}

module "eks_secondary" {
  source = "./modules/eks"
  providers = {
    aws = aws.secondary
  }

  environment        = var.environment
  region             = var.secondary_region
  cluster_name       = "${var.project_name}-${var.secondary_region}"
  cluster_version    = var.eks_cluster_version
  vpc_id             = module.vpc_secondary.vpc_id
  private_subnet_ids = module.vpc_secondary.private_subnet_ids
  node_instance_types = var.eks_node_instance_types
  node_desired_size  = var.eks_node_desired_size
  node_min_size      = var.eks_node_min_size
  node_max_size      = var.eks_node_max_size
}

# ──────────────────────────────────────────────
# Tertiary Region Infrastructure
# ──────────────────────────────────────────────
module "vpc_tertiary" {
  source = "./modules/vpc"
  providers = {
    aws = aws.tertiary
  }

  environment      = var.environment
  region           = var.tertiary_region
  vpc_cidr         = "10.2.0.0/16"
  azs              = ["${var.tertiary_region}a", "${var.tertiary_region}b", "${var.tertiary_region}c"]
  private_subnets  = ["10.2.1.0/24", "10.2.2.0/24", "10.2.3.0/24"]
  public_subnets   = ["10.2.101.0/24", "10.2.102.0/24", "10.2.103.0/24"]
  database_subnets = ["10.2.201.0/24", "10.2.202.0/24", "10.2.203.0/24"]
}

module "eks_tertiary" {
  source = "./modules/eks"
  providers = {
    aws = aws.tertiary
  }

  environment        = var.environment
  region             = var.tertiary_region
  cluster_name       = "${var.project_name}-${var.tertiary_region}"
  cluster_version    = var.eks_cluster_version
  vpc_id             = module.vpc_tertiary.vpc_id
  private_subnet_ids = module.vpc_tertiary.private_subnet_ids
  node_instance_types = var.eks_node_instance_types
  node_desired_size  = var.eks_node_desired_size
  node_min_size      = var.eks_node_min_size
  node_max_size      = var.eks_node_max_size
}

# ──────────────────────────────────────────────
# Aurora Global Database
# ──────────────────────────────────────────────
module "aurora_global" {
  source = "./modules/aurora"
  providers = {
    aws.primary   = aws.primary
    aws.secondary = aws.secondary
    aws.tertiary  = aws.tertiary
  }

  environment             = var.environment
  project_name            = var.project_name
  global_cluster_id       = "${var.project_name}-global-db"
  engine_version          = "16.4"
  primary_instance_class  = var.aurora_instance_class
  primary_instance_count  = var.aurora_primary_instance_count
  replica_instance_count  = var.aurora_replica_instance_count
  database_name           = "fintech_transactions"
  master_username         = var.db_master_username
  master_password         = var.db_master_password

  primary_subnet_ids   = module.vpc_primary.database_subnet_ids
  secondary_subnet_ids = module.vpc_secondary.database_subnet_ids
  tertiary_subnet_ids  = module.vpc_tertiary.database_subnet_ids

  primary_vpc_id   = module.vpc_primary.vpc_id
  secondary_vpc_id = module.vpc_secondary.vpc_id
  tertiary_vpc_id  = module.vpc_tertiary.vpc_id

  primary_vpc_cidr   = "10.0.0.0/16"
  secondary_vpc_cidr = "10.1.0.0/16"
  tertiary_vpc_cidr  = "10.2.0.0/16"
}

# ──────────────────────────────────────────────
# Route53 Health Checks & DNS Failover
# ──────────────────────────────────────────────
module "dns_failover" {
  source = "./modules/dns-failover"
  providers = {
    aws = aws.primary
  }

  environment      = var.environment
  domain_name      = var.domain_name
  hosted_zone_id   = var.hosted_zone_id

  primary_alb_dns     = module.eks_primary.alb_dns_name
  primary_alb_zone_id = module.eks_primary.alb_zone_id
  primary_region      = var.primary_region

  secondary_alb_dns     = module.eks_secondary.alb_dns_name
  secondary_alb_zone_id = module.eks_secondary.alb_zone_id
  secondary_region      = var.secondary_region

  tertiary_alb_dns     = module.eks_tertiary.alb_dns_name
  tertiary_alb_zone_id = module.eks_tertiary.alb_zone_id
  tertiary_region      = var.tertiary_region

  health_check_path = "/health"
}

# ──────────────────────────────────────────────
# CloudFront Distribution (Global Edge)
# ──────────────────────────────────────────────
module "cloudfront" {
  source = "./modules/cloudfront"
  providers = {
    aws = aws.primary
  }

  environment       = var.environment
  domain_name       = var.domain_name
  api_domain        = "api.${var.domain_name}"
  hosted_zone_id    = var.hosted_zone_id
  acm_certificate_arn = var.acm_certificate_arn
}

# ──────────────────────────────────────────────
# Failover Lambda (Automated DR)
# ──────────────────────────────────────────────
module "failover_lambda" {
  source = "./modules/failover-lambda"
  providers = {
    aws = aws.primary
  }

  environment        = var.environment
  project_name       = var.project_name
  hosted_zone_id     = var.hosted_zone_id
  global_cluster_id  = module.aurora_global.global_cluster_id
  api_domain         = "api.${var.domain_name}"
  primary_region     = var.primary_region
  secondary_region   = var.secondary_region
  tertiary_region    = var.tertiary_region

  primary_alb_dns      = module.eks_primary.alb_dns_name
  primary_alb_zone_id  = module.eks_primary.alb_zone_id
  secondary_alb_dns    = module.eks_secondary.alb_dns_name
  secondary_alb_zone_id = module.eks_secondary.alb_zone_id
  tertiary_alb_dns     = module.eks_tertiary.alb_dns_name
  tertiary_alb_zone_id = module.eks_tertiary.alb_zone_id

  primary_cluster_arn   = module.aurora_global.primary_cluster_arn
  secondary_cluster_arn = module.aurora_global.secondary_cluster_arn
  tertiary_cluster_arn  = module.aurora_global.tertiary_cluster_arn

  sns_alarm_topic_arn = module.dns_failover.sns_alarm_topic_arn
}
