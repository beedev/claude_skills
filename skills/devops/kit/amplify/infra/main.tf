# The web app of one environment on Amplify Hosting. Everything that differs per project is in ../settings.json.
terraform {
  required_version = ">= 1.11.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
  # release.py gives the bucket and the key: one state per environment, locked while in use
  backend "s3" {}
}

variable "environment" {
  type        = string
  description = "test or production"
  validation {
    condition     = contains(["test", "production"], var.environment)
    error_message = "The environment is test or production."
  }
}

variable "nobody" {
  type        = bool
  default     = false
  description = "Let nobody in. release.py uses it once, to see the site closed before anything is on it."
}

locals {
  settings = jsondecode(file("${path.module}/../settings.json"))
  env      = local.settings.environments[var.environment]
  id       = "${local.settings.name}-${var.environment}-web"
  closed   = try(length(local.env.allowed_cidrs), 0) > 0
  ranges   = var.nobody ? [] : try(local.env.allowed_cidrs, [])
  domain   = try(local.env.domain, null)
  tags     = { Project = local.settings.name, Environment = var.environment, ManagedBy = "elixa-release-kit" }
}

provider "aws" {
  region = local.settings.region
  default_tags {
    tags = local.tags
  }
}

# Amplify's address lists live in this region, wherever the app is
provider "aws" {
  alias  = "global"
  region = "us-east-1"
  default_tags {
    tags = local.tags
  }
}

resource "aws_amplify_app" "web" {
  name     = local.id
  platform = "WEB"
  # JSON: written as YAML, Terraform wants to change them on every run
  custom_headers = length(try(local.settings.web.headers, {})) == 0 ? null : jsonencode({
    customHeaders = [{ pattern = "**", headers = [for k, v in local.settings.web.headers : { key = k, value = v }] }]
  })

  # a page address the app itself knows, such as /orders/7, is answered with the app
  dynamic "custom_rule" {
    for_each = try(local.settings.web.fallback, null) == null ? [] : [local.settings.web.fallback]
    content {
      source = "/<*>"
      status = "404-200"
      target = custom_rule.value
    }
  }
}

resource "aws_amplify_branch" "web" {
  app_id            = aws_amplify_app.web.id
  branch_name       = var.environment
  stage             = var.environment == "production" ? "PRODUCTION" : "BETA"
  enable_auto_build = false
}

resource "aws_wafv2_ip_set" "allowed" {
  for_each           = local.closed ? { IPV4 = ".", IPV6 = ":" } : {}
  provider           = aws.global
  name               = "${local.id}-${lower(each.key)}"
  scope              = "CLOUDFRONT"
  ip_address_version = each.key
  addresses          = [for c in local.ranges : c if strcontains(c, ":") == (each.key == "IPV6")]
}

resource "aws_wafv2_web_acl" "closed" {
  count    = local.closed ? 1 : 0
  provider = aws.global
  name     = local.id
  scope    = "CLOUDFRONT"
  default_action {
    block {}
  }
  dynamic "rule" {
    for_each = { IPV4 = 0, IPV6 = 1 }
    content {
      name     = "allowed-${lower(rule.key)}"
      priority = rule.value
      action {
        allow {}
      }
      statement {
        ip_set_reference_statement {
          arn = aws_wafv2_ip_set.allowed[rule.key].arn
        }
      }
      visibility_config {
        cloudwatch_metrics_enabled = false
        metric_name                = "allowed-${lower(rule.key)}"
        sampled_requests_enabled   = false
      }
    }
  }
  visibility_config {
    cloudwatch_metrics_enabled = false
    metric_name                = local.id
    sampled_requests_enabled   = false
  }
}

resource "aws_wafv2_web_acl_association" "closed" {
  count        = local.closed ? 1 : 0
  provider     = aws.global
  resource_arn = aws_amplify_app.web.arn
  web_acl_arn  = aws_wafv2_web_acl.closed[0].arn
}

resource "aws_amplify_domain_association" "own" {
  count                 = local.domain == null ? 0 : 1
  app_id                = aws_amplify_app.web.id
  domain_name           = local.domain.name
  wait_for_verification = false # the domain's owner must first add the records this gives
  sub_domain {
    branch_name = aws_amplify_branch.web.branch_name
    prefix      = local.domain.prefix
  }
  dynamic "certificate_settings" {
    for_each = try(local.domain.certificate_arn, null) == null ? [] : [local.domain.certificate_arn]
    content {
      type                   = "CUSTOM"
      custom_certificate_arn = certificate_settings.value
    }
  }
}

output "app" {
  value = aws_amplify_app.web.id
}

output "address" {
  value = "https://${aws_amplify_branch.web.branch_name}.${aws_amplify_app.web.default_domain}"
}

output "records" {
  value = local.domain == null ? [] : compact(concat(
  [aws_amplify_domain_association.own[0].certificate_verification_dns_record], [for s in aws_amplify_domain_association.own[0].sub_domain : s.dns_record]))
}
