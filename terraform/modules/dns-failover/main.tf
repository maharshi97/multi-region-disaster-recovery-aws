# ──────────────────────────────────────────────
# Route53 Health Checks and DNS Failover
# Implements active-passive failover with health checks
# ──────────────────────────────────────────────

# ──────────────────────────────────────────────
# SNS Topic for Alarms
# ──────────────────────────────────────────────
resource "aws_sns_topic" "alarms" {
  name = "${var.environment}-dr-alarms"
}

# ──────────────────────────────────────────────
# Health Check: Primary Region
# ──────────────────────────────────────────────
resource "aws_route53_health_check" "primary" {
  fqdn              = var.primary_alb_dns
  port               = 443
  type               = "HTTPS"
  resource_path      = var.health_check_path
  failure_threshold  = 3
  request_interval   = 10
  measure_latency    = true
  regions            = ["us-east-1", "us-west-2", "eu-west-1"]

  tags = {
    Name   = "${var.environment}-primary-health-check"
    Region = var.primary_region
  }
}

resource "aws_cloudwatch_metric_alarm" "primary_health" {
  alarm_name          = "${var.environment}-primary-region-unhealthy"
  comparison_operator = "LessThanThreshold"
  evaluation_periods  = 2
  metric_name         = "HealthCheckStatus"
  namespace           = "AWS/Route53"
  period              = 60
  statistic           = "Minimum"
  threshold           = 1
  alarm_description   = "Primary region health check failed"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  dimensions = {
    HealthCheckId = aws_route53_health_check.primary.id
  }
}

# ──────────────────────────────────────────────
# Health Check: Secondary Region
# ──────────────────────────────────────────────
resource "aws_route53_health_check" "secondary" {
  fqdn              = var.secondary_alb_dns
  port               = 443
  type               = "HTTPS"
  resource_path      = var.health_check_path
  failure_threshold  = 3
  request_interval   = 10
  measure_latency    = true
  regions            = ["us-east-1", "us-west-2", "eu-west-1"]

  tags = {
    Name   = "${var.environment}-secondary-health-check"
    Region = var.secondary_region
  }
}

resource "aws_cloudwatch_metric_alarm" "secondary_health" {
  alarm_name          = "${var.environment}-secondary-region-unhealthy"
  comparison_operator = "LessThanThreshold"
  evaluation_periods  = 2
  metric_name         = "HealthCheckStatus"
  namespace           = "AWS/Route53"
  period              = 60
  statistic           = "Minimum"
  threshold           = 1
  alarm_description   = "Secondary region health check failed"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  dimensions = {
    HealthCheckId = aws_route53_health_check.secondary.id
  }
}

# ──────────────────────────────────────────────
# Health Check: Tertiary Region
# ──────────────────────────────────────────────
resource "aws_route53_health_check" "tertiary" {
  fqdn              = var.tertiary_alb_dns
  port               = 443
  type               = "HTTPS"
  resource_path      = var.health_check_path
  failure_threshold  = 3
  request_interval   = 10
  measure_latency    = true
  regions            = ["us-east-1", "us-west-2", "eu-west-1"]

  tags = {
    Name   = "${var.environment}-tertiary-health-check"
    Region = var.tertiary_region
  }
}

# ──────────────────────────────────────────────
# DNS Failover Records
# Primary → Secondary → Tertiary
# ──────────────────────────────────────────────
resource "aws_route53_record" "api_primary" {
  zone_id = var.hosted_zone_id
  name    = "api.${var.domain_name}"
  type    = "A"

  set_identifier = "primary"
  failover_routing_policy {
    type = "PRIMARY"
  }

  alias {
    name                   = var.primary_alb_dns
    zone_id                = var.primary_alb_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.primary.id
}

resource "aws_route53_record" "api_secondary" {
  zone_id = var.hosted_zone_id
  name    = "api.${var.domain_name}"
  type    = "A"

  set_identifier = "secondary"
  failover_routing_policy {
    type = "SECONDARY"
  }

  alias {
    name                   = var.secondary_alb_dns
    zone_id                = var.secondary_alb_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.secondary.id
}

# Latency-based routing for region-specific endpoints
resource "aws_route53_record" "api_latency_primary" {
  zone_id = var.hosted_zone_id
  name    = "api-regional.${var.domain_name}"
  type    = "A"

  set_identifier = "latency-primary"
  latency_routing_policy {
    region = var.primary_region
  }

  alias {
    name                   = var.primary_alb_dns
    zone_id                = var.primary_alb_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.primary.id
}

resource "aws_route53_record" "api_latency_secondary" {
  zone_id = var.hosted_zone_id
  name    = "api-regional.${var.domain_name}"
  type    = "A"

  set_identifier = "latency-secondary"
  latency_routing_policy {
    region = var.secondary_region
  }

  alias {
    name                   = var.secondary_alb_dns
    zone_id                = var.secondary_alb_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.secondary.id
}

resource "aws_route53_record" "api_latency_tertiary" {
  zone_id = var.hosted_zone_id
  name    = "api-regional.${var.domain_name}"
  type    = "A"

  set_identifier = "latency-tertiary"
  latency_routing_policy {
    region = var.tertiary_region
  }

  alias {
    name                   = var.tertiary_alb_dns
    zone_id                = var.tertiary_alb_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.tertiary.id
}
