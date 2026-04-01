# ──────────────────────────────────────────────
# Aurora Global Database spanning 3 regions
# Primary: us-east-1 | Secondary: us-west-2 | Tertiary: eu-west-1
#
# RPO < 1 minute achieved through Aurora Global Database replication
# RTO < 5 minutes via automated failover Lambda
# ──────────────────────────────────────────────

terraform {
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      version               = "~> 5.82"
      configuration_aliases = [aws.primary, aws.secondary, aws.tertiary]
    }
  }
}

# ──────────────────────────────────────────────
# Global Cluster (engine-level, region-agnostic)
# ──────────────────────────────────────────────
resource "aws_rds_global_cluster" "main" {
  provider = aws.primary

  global_cluster_identifier = var.global_cluster_id
  engine                    = "aurora-postgresql"
  engine_version            = var.engine_version
  database_name             = var.database_name
  storage_encrypted         = true
  deletion_protection       = true
}

# ──────────────────────────────────────────────
# Primary Region: Writer Cluster
# ──────────────────────────────────────────────
resource "aws_rds_cluster" "primary" {
  provider = aws.primary

  cluster_identifier        = "${var.project_name}-primary"
  global_cluster_identifier = aws_rds_global_cluster.main.id
  engine                    = "aurora-postgresql"
  engine_version            = var.engine_version
  database_name             = var.database_name
  master_username           = var.master_username
  master_password           = var.master_password
  db_subnet_group_name      = aws_db_subnet_group.primary.name
  vpc_security_group_ids    = [aws_security_group.aurora_primary.id]

  backup_retention_period      = 35
  preferred_backup_window      = "03:00-04:00"
  preferred_maintenance_window = "sun:04:00-sun:05:00"
  storage_encrypted            = true
  copy_tags_to_snapshot        = true
  deletion_protection          = true
  skip_final_snapshot          = false
  final_snapshot_identifier    = "${var.project_name}-primary-final"

  enabled_cloudwatch_logs_exports = ["postgresql"]

  tags = {
    Name = "${var.project_name}-primary-cluster"
    Role = "primary"
  }
}

resource "aws_rds_cluster_instance" "primary" {
  provider = aws.primary

  count              = var.primary_instance_count
  identifier         = "${var.project_name}-primary-${count.index}"
  cluster_identifier = aws_rds_cluster.primary.id
  instance_class     = var.primary_instance_class
  engine             = "aurora-postgresql"
  engine_version     = var.engine_version

  performance_insights_enabled = true
  monitoring_interval          = 15
  monitoring_role_arn          = aws_iam_role.rds_monitoring_primary.arn

  tags = {
    Name = "${var.project_name}-primary-instance-${count.index}"
  }
}

resource "aws_db_subnet_group" "primary" {
  provider = aws.primary

  name       = "${var.project_name}-primary"
  subnet_ids = var.primary_subnet_ids

  tags = {
    Name = "${var.project_name}-primary-subnet-group"
  }
}

resource "aws_security_group" "aurora_primary" {
  provider = aws.primary

  name_prefix = "${var.project_name}-aurora-primary-"
  vpc_id      = var.primary_vpc_id
  description = "Aurora primary cluster security group"

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [var.primary_vpc_cidr]
    description = "PostgreSQL from primary VPC"
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle {
    create_before_destroy = true
  }
}

# ──────────────────────────────────────────────
# Secondary Region: Read Replica Cluster
# ──────────────────────────────────────────────
resource "aws_rds_cluster" "secondary" {
  provider = aws.secondary

  cluster_identifier        = "${var.project_name}-secondary"
  global_cluster_identifier = aws_rds_global_cluster.main.id
  engine                    = "aurora-postgresql"
  engine_version            = var.engine_version
  db_subnet_group_name      = aws_db_subnet_group.secondary.name
  vpc_security_group_ids    = [aws_security_group.aurora_secondary.id]

  backup_retention_period = 35
  storage_encrypted       = true
  deletion_protection     = true
  skip_final_snapshot     = false
  final_snapshot_identifier = "${var.project_name}-secondary-final"

  depends_on = [aws_rds_cluster.primary]

  tags = {
    Name = "${var.project_name}-secondary-cluster"
    Role = "secondary"
  }
}

resource "aws_rds_cluster_instance" "secondary" {
  provider = aws.secondary

  count              = var.replica_instance_count
  identifier         = "${var.project_name}-secondary-${count.index}"
  cluster_identifier = aws_rds_cluster.secondary.id
  instance_class     = var.primary_instance_class
  engine             = "aurora-postgresql"
  engine_version     = var.engine_version

  performance_insights_enabled = true

  tags = {
    Name = "${var.project_name}-secondary-instance-${count.index}"
  }
}

resource "aws_db_subnet_group" "secondary" {
  provider = aws.secondary

  name       = "${var.project_name}-secondary"
  subnet_ids = var.secondary_subnet_ids

  tags = {
    Name = "${var.project_name}-secondary-subnet-group"
  }
}

resource "aws_security_group" "aurora_secondary" {
  provider = aws.secondary

  name_prefix = "${var.project_name}-aurora-secondary-"
  vpc_id      = var.secondary_vpc_id
  description = "Aurora secondary cluster security group"

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [var.secondary_vpc_cidr]
    description = "PostgreSQL from secondary VPC"
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle {
    create_before_destroy = true
  }
}

# ──────────────────────────────────────────────
# Tertiary Region: Read Replica Cluster
# ──────────────────────────────────────────────
resource "aws_rds_cluster" "tertiary" {
  provider = aws.tertiary

  cluster_identifier        = "${var.project_name}-tertiary"
  global_cluster_identifier = aws_rds_global_cluster.main.id
  engine                    = "aurora-postgresql"
  engine_version            = var.engine_version
  db_subnet_group_name      = aws_db_subnet_group.tertiary.name
  vpc_security_group_ids    = [aws_security_group.aurora_tertiary.id]

  backup_retention_period = 35
  storage_encrypted       = true
  deletion_protection     = true
  skip_final_snapshot     = false
  final_snapshot_identifier = "${var.project_name}-tertiary-final"

  depends_on = [aws_rds_cluster.secondary]

  tags = {
    Name = "${var.project_name}-tertiary-cluster"
    Role = "tertiary"
  }
}

resource "aws_rds_cluster_instance" "tertiary" {
  provider = aws.tertiary

  count              = var.replica_instance_count
  identifier         = "${var.project_name}-tertiary-${count.index}"
  cluster_identifier = aws_rds_cluster.tertiary.id
  instance_class     = var.primary_instance_class
  engine             = "aurora-postgresql"
  engine_version     = var.engine_version

  performance_insights_enabled = true

  tags = {
    Name = "${var.project_name}-tertiary-instance-${count.index}"
  }
}

resource "aws_db_subnet_group" "tertiary" {
  provider = aws.tertiary

  name       = "${var.project_name}-tertiary"
  subnet_ids = var.tertiary_subnet_ids

  tags = {
    Name = "${var.project_name}-tertiary-subnet-group"
  }
}

resource "aws_security_group" "aurora_tertiary" {
  provider = aws.tertiary

  name_prefix = "${var.project_name}-aurora-tertiary-"
  vpc_id      = var.tertiary_vpc_id
  description = "Aurora tertiary cluster security group"

  ingress {
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = [var.tertiary_vpc_cidr]
    description = "PostgreSQL from tertiary VPC"
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  lifecycle {
    create_before_destroy = true
  }
}

# ──────────────────────────────────────────────
# Enhanced Monitoring IAM Role (Primary)
# ──────────────────────────────────────────────
resource "aws_iam_role" "rds_monitoring_primary" {
  provider = aws.primary

  name = "${var.project_name}-rds-monitoring-primary"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "monitoring.rds.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "rds_monitoring_primary" {
  provider = aws.primary

  role       = aws_iam_role.rds_monitoring_primary.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}
