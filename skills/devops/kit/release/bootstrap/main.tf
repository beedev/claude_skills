# The one step a person with admin rights runs, once:   terraform init && terraform apply
#
# It makes the store for Terraform's state and the release records, the image store, and every role. The pipeline can
# use these roles but can never make or change one, so a hijacked pipeline cannot give itself more rights.
# The state file it leaves here holds no secret: commit it.

terraform {
  required_version = ">= 1.11.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
}

provider "aws" {
  region = local.region
  default_tags {
    tags = {
      Project   = local.name
      ManagedBy = "elixa-release-kit"
    }
  }
}

variable "make_github_sign_in" {
  type        = bool
  default     = true
  description = "false when this AWS account already trusts token.actions.githubusercontent.com"
}

data "aws_caller_identity" "this" {}

locals {
  settings = jsondecode(file("${path.module}/../settings.json"))
  name     = local.settings.name
  region   = local.settings.region
  account  = data.aws_caller_identity.this.account_id
  store    = "${local.name}-release-${local.account}"
  issuer   = "token.actions.githubusercontent.com"
  github   = "arn:aws:iam::${local.account}:oidc-provider/${local.issuer}"
  envs     = toset(["test", "production"])
  images   = toset(["backend", "keyflow"])

  # who may take which role: only a job of this repository that runs in that GitHub environment, or its pull requests
  subjects = {
    test       = "repo:${local.settings.repository_subject}:environment:test"
    production = "repo:${local.settings.repository_subject}:environment:production"
    preview    = "repo:${local.settings.repository_subject}:pull_request"
  }
}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.make_github_sign_in ? 1 : 0
  url            = "https://${local.issuer}"
  client_id_list = ["sts.amazonaws.com"]
}

# --- the store: Terraform's state, build records, release records ----------------------------------------------

#trivy:ignore:AVD-AWS-0089
resource "aws_s3_bucket" "store" {
  bucket = local.store
}

resource "aws_s3_bucket_public_access_block" "store" {
  bucket                  = aws_s3_bucket.store.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "store" {
  bucket = aws_s3_bucket.store.id
  versioning_configuration { status = "Enabled" }
}

#trivy:ignore:AVD-AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "store" {
  bucket = aws_s3_bucket.store.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

#trivy:ignore:AVD-AWS-0033
resource "aws_ecr_repository" "this" {
  for_each             = local.images
  name                 = "${local.name}/${each.value}"
  image_tag_mutability = "IMMUTABLE" # what passed in test is what production gets
  image_scanning_configuration { scan_on_push = true }
}

# --- the roles the containers use --------------------------------------------------------------------------------

data "aws_iam_policy_document" "containers" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "start" {
  for_each           = local.envs
  name               = "${local.name}-${each.value}-start"
  description        = "ECS uses it to start the app: fetch the image, read the secrets, write the logs"
  assume_role_policy = data.aws_iam_policy_document.containers.json
}

resource "aws_iam_role_policy" "start" {
  for_each = local.envs
  name     = "start"
  role     = aws_iam_role.start[each.value].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"], Resource = [for r in aws_ecr_repository.this : r.arn] },
    { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = "arn:aws:secretsmanager:${local.region}:${local.account}:secret:${local.name}-${each.value}/*" },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "arn:aws:logs:${local.region}:${local.account}:log-group:/${local.name}-${each.value}/*" },
  ] })
}

resource "aws_iam_role" "app" {
  for_each           = local.envs
  name               = "${local.name}-${each.value}-app"
  description        = "The app itself: its own files, nothing else"
  assume_role_policy = data.aws_iam_policy_document.containers.json
}

resource "aws_iam_role_policy" "app" {
  for_each = local.envs
  name     = "files"
  role     = aws_iam_role.app[each.value].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "arn:aws:s3:::${local.name}-${each.value}-files-${local.account}/*" },
    { Effect = "Allow", Action = "s3:ListBucket", Resource = "arn:aws:s3:::${local.name}-${each.value}-files-${local.account}" },
  ] })
}

# --- the roles the pipeline uses --------------------------------------------------------------------------------

data "aws_iam_policy_document" "pipeline" {
  for_each = local.subjects
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.github]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.issuer}:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.issuer}:sub"
      values   = [each.value]
    }
    # GitHub makes an environment for any branch that names one, so the environment alone proves nothing
    dynamic "condition" {
      for_each = each.key == "preview" ? [] : [try(local.settings.branch, "main")]
      content {
        test     = "StringEquals"
        variable = "${local.issuer}:ref"
        values   = ["refs/heads/${condition.value}"]
      }
    }
  }
}

resource "aws_iam_role" "release" {
  for_each             = local.envs
  name                 = "${local.name}-release-${each.value}"
  description          = "The pipeline's role for ${each.value}, and only for ${each.value}"
  assume_role_policy   = data.aws_iam_policy_document.pipeline[each.value].json
  max_session_duration = 7200
  depends_on           = [aws_iam_openid_connect_provider.github]
}

resource "aws_iam_role" "preview" {
  name               = "${local.name}-release-preview"
  description        = "Pull requests: may look at the test environment, may change nothing"
  assume_role_policy = data.aws_iam_policy_document.pipeline["preview"].json
  depends_on         = [aws_iam_openid_connect_provider.github]
}

resource "aws_iam_role_policy" "release_look" {
  for_each = local.envs
  name     = "look"
  role     = aws_iam_role.release[each.value].id
  policy   = jsonencode({ Version = "2012-10-17", Statement = local.look[each.value] })
}

resource "aws_iam_role_policy" "release_change" {
  for_each = local.envs
  name     = "change"
  role     = aws_iam_role.release[each.value].id
  policy   = jsonencode({ Version = "2012-10-17", Statement = local.change[each.value] })
}

resource "aws_iam_role_policy" "release_network" {
  for_each = local.envs
  name     = "network"
  role     = aws_iam_role.release[each.value].id
  policy   = jsonencode({ Version = "2012-10-17", Statement = local.network[each.value] })
}

resource "aws_iam_role_policy" "production_keeps_data" {
  name   = "never-delete-data"
  role   = aws_iam_role.release["production"].id
  policy = jsonencode({ Version = "2012-10-17", Statement = local.keep_data })
}

resource "aws_iam_role_policy" "preview" {
  name   = "look"
  role   = aws_iam_role.preview.id
  policy = jsonencode({ Version = "2012-10-17", Statement = local.look["test"] })
}

output "role_test" { value = aws_iam_role.release["test"].arn }
output "role_production" { value = aws_iam_role.release["production"].arn }
output "role_preview" { value = aws_iam_role.preview.arn }
output "store" { value = aws_s3_bucket.store.bucket }
