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

provider "aws" {
  region = local.settings.region
  default_tags {
    tags = {
      Project     = local.settings.name
      Environment = var.environment
      ManagedBy   = "elixa-release-kit"
    }
  }
}
