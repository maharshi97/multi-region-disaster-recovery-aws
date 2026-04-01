output "lambda_arn" {
  value = aws_lambda_function.failover.arn
}

output "lambda_function_name" {
  value = aws_lambda_function.failover.function_name
}

output "failover_notifications_topic_arn" {
  value = aws_sns_topic.failover_notifications.arn
}
