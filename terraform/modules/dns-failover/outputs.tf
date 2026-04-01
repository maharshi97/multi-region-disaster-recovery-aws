output "primary_health_check_id" {
  value = aws_route53_health_check.primary.id
}

output "secondary_health_check_id" {
  value = aws_route53_health_check.secondary.id
}

output "tertiary_health_check_id" {
  value = aws_route53_health_check.tertiary.id
}

output "sns_alarm_topic_arn" {
  value = aws_sns_topic.alarms.arn
}
