output "load_balancer" {
  description = "Point the environment's domain name at this"
  value       = aws_lb.this.dns_name
}
output "target_group" { value = aws_lb_target_group.app.arn }
output "private_subnets" { value = local.private_subnets }
output "app_security_group" { value = aws_security_group.app.id }
output "database" { value = aws_db_instance.this.identifier }
