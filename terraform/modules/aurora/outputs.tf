output "global_cluster_id" {
  value = aws_rds_global_cluster.main.id
}

output "primary_endpoint" {
  value = aws_rds_cluster.primary.endpoint
}

output "primary_reader_endpoint" {
  value = aws_rds_cluster.primary.reader_endpoint
}

output "secondary_endpoint" {
  value = aws_rds_cluster.secondary.endpoint
}

output "tertiary_endpoint" {
  value = aws_rds_cluster.tertiary.endpoint
}

output "primary_cluster_arn" {
  value = aws_rds_cluster.primary.arn
}

output "secondary_cluster_arn" {
  value = aws_rds_cluster.secondary.arn
}

output "tertiary_cluster_arn" {
  value = aws_rds_cluster.tertiary.arn
}
