# The app's containers on ECS Fargate, behind a load balancer with HTTPS.
#
# Terraform makes the service with no copies running. release.py switches versions: a database change must run after the
# environment is ready and before the new version starts, and Terraform has no such moment.

resource "aws_cloudwatch_log_group" "app" {
  name              = "/${local.id}/app"
  retention_in_days = local.is_prod ? 90 : 14
}

# The load balancer must be reachable from the listed addresses; its security group decides which.
#trivy:ignore:AVD-AWS-0053
resource "aws_lb" "this" {
  name                       = local.id
  load_balancer_type         = "application"
  subnets                    = local.public_subnets
  security_groups            = [aws_security_group.lb.id]
  drop_invalid_header_fields = true
  enable_deletion_protection = local.is_prod
  depends_on                 = [aws_internet_gateway.this, aws_route_table.public] # AWS refuses it in a network without a way out
}

resource "aws_lb_target_group" "app" {
  name                 = local.id
  port                 = local.backend.port
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = local.vpc_id
  deregistration_delay = 20
  health_check {
    path                = local.backend.health
    interval            = 10
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.this.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = local.env.certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}

resource "aws_ecs_cluster" "this" {
  name = local.id
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

locals {
  facts = {
    db_host      = aws_db_instance.this.address
    db_port      = tostring(aws_db_instance.this.port)
    db_name      = aws_db_instance.this.db_name
    db_user      = aws_db_instance.this.username
    files_bucket = aws_s3_bucket.files.bucket
    region       = local.settings.region
    domain       = local.env.domain
  }
  # "{db_host}" and the others in a setting's value become the real ones
  environment = { for k, v in merge(local.backend.environment, try(local.env.environment, {})) : k =>
    replace(replace(replace(replace(replace(replace(replace(v,
      "{db_host}", local.facts.db_host), "{db_port}", local.facts.db_port), "{db_name}", local.facts.db_name),
      "{db_user}", local.facts.db_user), "{files_bucket}", local.facts.files_bucket), "{region}", local.facts.region),
  "{domain}", local.facts.domain) }
}

# The template release.py copies for each version, putting the version's image in. It never runs itself.
resource "aws_ecs_task_definition" "template" {
  family                   = "${local.id}-template"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = local.env.cpu
  memory                   = local.env.memory
  execution_role_arn       = "arn:aws:iam::${local.account}:role/${local.id}-start"
  task_role_arn            = "arn:aws:iam::${local.account}:role/${local.id}-app"
  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = local.backend.architecture
  }
  container_definitions = jsonencode([{
    name         = "app"
    image        = "release.py-puts-the-image-here"
    essential    = true
    portMappings = [{ containerPort = local.backend.port, hostPort = local.backend.port, protocol = "tcp" }]
    environment  = [for k in sort(keys(local.environment)) : { name = k, value = local.environment[k] }]
    secrets = concat(
      [{ name = local.backend.database_password_variable, valueFrom = aws_secretsmanager_secret.db.arn }],
      [for s in sort(keys(aws_secretsmanager_secret.app)) : { name = s, valueFrom = aws_secretsmanager_secret.app[s].arn }]
    )
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = local.settings.region
        awslogs-stream-prefix = "app"
      }
    }
  }])
}

resource "aws_ecs_service" "app" {
  name                               = "app"
  cluster                            = aws_ecs_cluster.this.id
  task_definition                    = aws_ecs_task_definition.template.arn
  desired_count                      = 0
  launch_type                        = "FARGATE"
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  health_check_grace_period_seconds  = try(local.backend.start_seconds, 60)
  # A second safety. release.py's verify decides whether a release worked.
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets          = local.private_subnets
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = false
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "app"
    container_port   = local.backend.port
  }
  lifecycle {
    ignore_changes = [task_definition, desired_count] # release.py's
  }
  depends_on = [aws_lb_listener.https]
}
