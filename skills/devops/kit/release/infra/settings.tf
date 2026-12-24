# Everything that differs per project is in ../settings.json. These recipes are never edited per project.

variable "environment" {
  type        = string
  description = "test or production"
  validation {
    condition     = contains(["test", "production"], var.environment)
    error_message = "The environment is test or production."
  }
}

data "aws_caller_identity" "this" {}
data "aws_availability_zones" "this" { state = "available" }

locals {
  settings = jsondecode(file("${path.module}/../settings.json"))
  env      = local.settings.environments[var.environment]
  backend  = local.settings.backend
  id       = "${local.settings.name}-${var.environment}"
  account  = data.aws_caller_identity.this.account_id
  is_prod  = var.environment == "production"
}
