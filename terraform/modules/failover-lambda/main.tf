# ──────────────────────────────────────────────
# Failover Lambda — automated DR orchestrator
# Triggered by CloudWatch Alarms via SNS
# ──────────────────────────────────────────────

data "archive_file" "failover_lambda" {
  type        = "zip"
  source_file = "${path.module}/../../../../app/failover_lambda.py"
  output_path = "${path.module}/failover_lambda.zip"
}

resource "aws_lambda_function" "failover" {
  function_name    = "${var.project_name}-failover-orchestrator"
  description      = "Automated DR failover orchestrator for multi-region infrastructure"
  role             = aws_iam_role.failover_lambda.arn
  handler          = "failover_lambda.handler"
  runtime          = "python3.12"
  timeout          = 300
  memory_size      = 256
  filename         = data.archive_file.failover_lambda.output_path
  source_code_hash = data.archive_file.failover_lambda.output_base64sha256

  environment {
    variables = {
      HOSTED_ZONE_ID        = var.hosted_zone_id
      GLOBAL_CLUSTER_ID     = var.global_cluster_id
      API_DOMAIN            = var.api_domain
      SNS_TOPIC_ARN         = aws_sns_topic.failover_notifications.arn
      PRIMARY_REGION        = var.primary_region
      PRIMARY_ALB_DNS       = var.primary_alb_dns
      PRIMARY_ALB_ZONE_ID   = var.primary_alb_zone_id
      PRIMARY_CLUSTER_ARN   = var.primary_cluster_arn
      SECONDARY_ALB_DNS     = var.secondary_alb_dns
      SECONDARY_ALB_ZONE_ID = var.secondary_alb_zone_id
      SECONDARY_CLUSTER_ARN = var.secondary_cluster_arn
      TERTIARY_ALB_DNS      = var.tertiary_alb_dns
      TERTIARY_ALB_ZONE_ID  = var.tertiary_alb_zone_id
      TERTIARY_CLUSTER_ARN  = var.tertiary_cluster_arn
    }
  }

  dead_letter_config {
    target_arn = aws_sqs_queue.failover_dlq.arn
  }

  tags = {
    Name        = "${var.project_name}-failover-lambda"
    Environment = var.environment
  }
}

# SNS subscription: alarm topic → Lambda
resource "aws_sns_topic_subscription" "alarm_to_lambda" {
  topic_arn = var.sns_alarm_topic_arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.failover.arn
}

resource "aws_lambda_permission" "sns_invoke" {
  statement_id  = "AllowSNSInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.failover.function_name
  principal     = "sns.amazonaws.com"
  source_arn    = var.sns_alarm_topic_arn
}

# SNS topic for failover notifications (separate from alarm topic)
resource "aws_sns_topic" "failover_notifications" {
  name = "${var.project_name}-failover-notifications"
}

# DLQ for failed Lambda invocations
resource "aws_sqs_queue" "failover_dlq" {
  name                      = "${var.project_name}-failover-dlq"
  message_retention_seconds = 1209600
}

# ──────────────────────────────────────────────
# IAM Role for Lambda
# ──────────────────────────────────────────────
resource "aws_iam_role" "failover_lambda" {
  name = "${var.project_name}-failover-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "failover_lambda" {
  name = "failover-permissions"
  role = aws_iam_role.failover_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "route53:ChangeResourceRecordSets",
          "route53:GetHealthCheck",
          "route53:GetHealthCheckStatus",
          "route53:ListHealthChecks",
          "route53:ListTagsForResource",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "rds:RemoveFromGlobalCluster",
          "rds:DescribeDBClusters",
          "rds:DescribeGlobalClusters",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "sns:Publish",
        ]
        Resource = aws_sns_topic.failover_notifications.arn
      },
      {
        Effect = "Allow"
        Action = [
          "cloudwatch:PutMetricData",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Effect = "Allow"
        Action = [
          "sqs:SendMessage",
        ]
        Resource = aws_sqs_queue.failover_dlq.arn
      },
    ]
  })
}
