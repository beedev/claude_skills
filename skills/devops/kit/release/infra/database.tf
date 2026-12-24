# PostgreSQL on RDS. Not reachable from outside, encrypted, backed up.

resource "aws_db_subnet_group" "this" {
  name       = local.id
  subnet_ids = local.private_subnets
}

# The first password is random and nobody ever learns it: it is not in the state, the plan or the logs. release.py then
# sets the real one and keeps it only in the secret below.
ephemeral "aws_secretsmanager_random_password" "first" {
  password_length     = 40
  exclude_punctuation = true
}

resource "aws_db_parameter_group" "this" {
  name   = local.id
  family = "postgres${local.env.database.version}"
  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "pending-reboot" # how AWS stores it; any other word would be a "change" in every release
  }
}

resource "aws_db_instance" "this" {
  identifier                          = local.id
  engine                              = "postgres"
  engine_version                      = local.env.database.version
  instance_class                      = local.env.database.size
  allocated_storage                   = local.env.database.storage_gb
  max_allocated_storage               = local.env.database.storage_gb * 5
  storage_type                        = "gp3"
  storage_encrypted                   = true
  db_name                             = replace(local.settings.name, "-", "_")
  username                            = "app_owner"
  password_wo                         = ephemeral.aws_secretsmanager_random_password.first.random_password
  password_wo_version                 = 1
  parameter_group_name                = aws_db_parameter_group.this.name
  db_subnet_group_name                = aws_db_subnet_group.this.name
  vpc_security_group_ids              = [aws_security_group.db.id]
  publicly_accessible                 = false
  multi_az                            = try(local.env.database.standby, local.is_prod)
  backup_retention_period             = local.env.database.backup_days
  copy_tags_to_snapshot               = true
  auto_minor_version_upgrade          = true
  iam_database_authentication_enabled = true
  performance_insights_enabled        = true
  deletion_protection                 = local.is_prod
  skip_final_snapshot                 = !local.is_prod
  final_snapshot_identifier           = local.is_prod ? "${local.id}-final" : null
  delete_automated_backups            = !local.is_prod
}

resource "aws_secretsmanager_secret" "db" {
  name                    = "${local.id}/database-password"
  description             = "Set by release.py. Never written by a person."
  recovery_window_in_days = local.is_prod ? 30 : 0
}

# The app's other secrets start empty. A person puts the values in, in the AWS console; no file ever holds them.
resource "aws_secretsmanager_secret" "app" {
  for_each                = toset(try(local.backend.secrets, []))
  name                    = "${local.id}/${each.value}"
  description             = "A person puts the value in, in the AWS console"
  recovery_window_in_days = local.is_prod ? 30 : 0
}
