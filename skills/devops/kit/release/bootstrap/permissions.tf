# What each pipeline role may do. Everything is tied to the environment, by name where AWS allows it and by the
# Environment tag for the network, which has no names.

locals {
  arn = { for e in local.envs : e => {
    id     = "${local.name}-${e}"
    files  = "arn:aws:s3:::${local.name}-${e}-files-${local.account}"
    region = "${local.region}:${local.account}"
  } }

  look = { for e, a in local.arn : e => [
    {
      Sid    = "SeeSettings"
      Effect = "Allow"
      Action = [
        "ec2:Describe*", "rds:Describe*", "rds:ListTagsForResource", "elasticloadbalancing:Describe*",
        "ecs:Describe*", "ecs:List*", "logs:DescribeLogGroups", "logs:ListTagsForResource", "budgets:ViewBudget",
        "budgets:ListTagsForResource", "secretsmanager:GetRandomPassword", "acm:DescribeCertificate",
      ]
      Resource = "*"
    },
    {
      Sid      = "SeeOwnSecretsButNotTheirValues"
      Effect   = "Allow"
      Action   = ["secretsmanager:DescribeSecret", "secretsmanager:GetResourcePolicy", "secretsmanager:ListSecretVersionIds"]
      Resource = "arn:aws:secretsmanager:${a.region}:secret:${a.id}/*"
    },
    {
      Sid    = "SeeOwnFilesBucketSettings"
      Effect = "Allow"
      Action = [
        "s3:ListBucket", "s3:ListTagsForResource", "s3:GetBucket*", "s3:GetEncryptionConfiguration", "s3:GetLifecycleConfiguration",
        "s3:GetAccelerateConfiguration", "s3:GetReplicationConfiguration",
      ]
      Resource = a.files
    },
    {
      Sid      = "ReadOwnState"
      Effect   = "Allow"
      Action   = "s3:GetObject"
      Resource = ["arn:aws:s3:::${local.store}/state/${e}.tfstate", "arn:aws:s3:::${local.store}/records/${e}/*"]
    },
    { Sid = "ListStore", Effect = "Allow", Action = "s3:ListBucket", Resource = "arn:aws:s3:::${local.store}" },
  ] }

  change = { for e, a in local.arn : e => concat([
    {
      Sid      = "OwnStateAndRecords"
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject"]
      Resource = ["arn:aws:s3:::${local.store}/state/${e}.*", "arn:aws:s3:::${local.store}/records/${e}/*"]
    },
    { Sid = "OwnStateLock", Effect = "Allow", Action = "s3:DeleteObject", Resource = "arn:aws:s3:::${local.store}/state/${e}.tfstate.tflock" },
    { Sid = "SignInToImages", Effect = "Allow", Action = "ecr:GetAuthorizationToken", Resource = "*" },
    {
      Sid      = "OwnFilesBucket"
      Effect   = "Allow"
      Action   = "s3:*"
      Resource = [a.files, "${a.files}/*"]
    },
    {
      Sid    = "OwnDatabase"
      Effect = "Allow"
      Action = [
        "rds:CreateDB*", "rds:ModifyDB*", "rds:DeleteDB*", "rds:AddTagsToResource", "rds:RemoveTagsFromResource",
        "rds:ResetDBParameterGroup", "rds:RebootDBInstance",
      ]
      Resource = [
        "arn:aws:rds:${a.region}:db:${a.id}", "arn:aws:rds:${a.region}:subgrp:${a.id}", "arn:aws:rds:${a.region}:pg:${a.id}",
        "arn:aws:rds:${a.region}:og:default*", "arn:aws:rds:${a.region}:snapshot:${a.id}-final",
      ]
    },
    {
      Sid    = "OwnSecrets"
      Effect = "Allow"
      Action = [
        "secretsmanager:CreateSecret", "secretsmanager:UpdateSecret", "secretsmanager:DeleteSecret",
        "secretsmanager:PutSecretValue", "secretsmanager:TagResource", "secretsmanager:UntagResource",
      ]
      Resource = "arn:aws:secretsmanager:${a.region}:secret:${a.id}/*"
    },
    {
      Sid    = "OwnLoadBalancer"
      Effect = "Allow"
      Action = [
        "elasticloadbalancing:Create*", "elasticloadbalancing:Modify*", "elasticloadbalancing:Delete*",
        "elasticloadbalancing:SetSecurityGroups", "elasticloadbalancing:SetSubnets",
        "elasticloadbalancing:AddTags", "elasticloadbalancing:RemoveTags",
      ]
      Resource = [
        "arn:aws:elasticloadbalancing:${a.region}:loadbalancer/app/${a.id}/*",
        "arn:aws:elasticloadbalancing:${a.region}:listener/app/${a.id}/*",
        "arn:aws:elasticloadbalancing:${a.region}:targetgroup/${a.id}/*",
      ]
    },
    {
      Sid    = "OwnContainers"
      Effect = "Allow"
      Action = [
        "ecs:CreateCluster", "ecs:UpdateCluster", "ecs:UpdateClusterSettings", "ecs:DeleteCluster", "ecs:CreateService",
        "ecs:UpdateService", "ecs:DeleteService", "ecs:RegisterTaskDefinition", "ecs:StopTask",
        "ecs:TagResource", "ecs:UntagResource",
      ]
      Resource = [
        "arn:aws:ecs:${a.region}:cluster/${a.id}", "arn:aws:ecs:${a.region}:service/${a.id}/*",
        "arn:aws:ecs:${a.region}:task/${a.id}/*", "arn:aws:ecs:${a.region}:task-definition/${a.id}-*:*",
      ]
    },
    {
      Sid       = "RunInOwnClusterOnly"
      Effect    = "Allow"
      Action    = "ecs:RunTask"
      Resource  = "arn:aws:ecs:${a.region}:task-definition/${a.id}-*:*"
      Condition = { ArnEquals = { "ecs:cluster" = "arn:aws:ecs:${a.region}:cluster/${a.id}" } }
    },
    # AWS cannot tie this one to a name. It only retires a version's settings; running copies are not touched.
    { Sid = "RetireContainerSettings", Effect = "Allow", Action = "ecs:DeregisterTaskDefinition", Resource = "*" },
    {
      Sid       = "GiveContainersTheirOwnRoles"
      Effect    = "Allow"
      Action    = "iam:PassRole"
      Resource  = [aws_iam_role.start[e].arn, aws_iam_role.app[e].arn]
      Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } }
    },
    {
      Sid    = "OwnLogs"
      Effect = "Allow"
      Action = [
        "logs:CreateLogGroup", "logs:DeleteLogGroup", "logs:PutRetentionPolicy", "logs:DeleteRetentionPolicy",
        "logs:TagResource", "logs:UntagResource", "logs:GetLogEvents", "logs:DescribeLogStreams",
      ]
      Resource = "arn:aws:logs:${a.region}:log-group:/${a.id}/*"
    },
    {
      Sid      = "OwnBudget"
      Effect   = "Allow"
      Action   = ["budgets:ModifyBudget", "budgets:TagResource", "budgets:UntagResource"]
      Resource = "arn:aws:budgets::${local.account}:budget/${a.id}"
    },
    {
      Sid       = "FirstUseOfAService"
      Effect    = "Allow"
      Action    = "iam:CreateServiceLinkedRole"
      Resource  = "arn:aws:iam::*:role/aws-service-role/*"
      Condition = { StringEquals = { "iam:AWSServiceName" = ["ecs.amazonaws.com", "elasticloadbalancing.amazonaws.com", "rds.amazonaws.com"] } }
    },
    ],
    # images are built once, by the test release; production may only read them, and the record of what passed
    { test = [
      {
        Sid    = "PublishImages"
        Effect = "Allow"
        Action = [
          "ecr:DescribeRepositories", "ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload",
          "ecr:PutImage", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:DescribeImages",
        ]
        Resource = [for r in aws_ecr_repository.this : r.arn]
      },
      { Sid = "BuildRecords", Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "arn:aws:s3:::${local.store}/builds/*" },
      ], production = [
      { Sid = "SeeImages", Effect = "Allow", Action = ["ecr:BatchGetImage", "ecr:DescribeImages"], Resource = [for r in aws_ecr_repository.this : r.arn] },
      { Sid = "SeeWhatPassedInTest", Effect = "Allow", Action = "s3:GetObject", Resource = ["arn:aws:s3:::${local.store}/builds/*", "arn:aws:s3:::${local.store}/records/test/*"] },
    ] }[e]
  ) }

  network = { for e, a in local.arn : e => [
    {
      Sid    = "MakeOnlyTaggedNetworkParts"
      Effect = "Allow"
      Action = [
        "ec2:CreateVpc", "ec2:CreateSubnet", "ec2:CreateInternetGateway", "ec2:CreateNatGateway", "ec2:CreateRouteTable",
        "ec2:AllocateAddress", "ec2:CreateSecurityGroup", "ec2:AuthorizeSecurityGroupIngress", "ec2:AuthorizeSecurityGroupEgress",
      ]
      Resource  = "arn:aws:ec2:${a.region}:*/*"
      Condition = { StringEquals = { "aws:RequestTag/Project" = local.name, "aws:RequestTag/Environment" = e } }
    },
    {
      Sid    = "ChangeOnlyOwnNetworkParts"
      Effect = "Allow"
      Action = [
        "ec2:CreateSubnet", "ec2:CreateNatGateway", "ec2:CreateRouteTable", "ec2:CreateSecurityGroup", "ec2:CreateRoute",
        "ec2:ReplaceRoute", "ec2:DeleteRoute", "ec2:AssociateRouteTable", "ec2:DisassociateRouteTable",
        "ec2:ReplaceRouteTableAssociation", "ec2:AttachInternetGateway", "ec2:DetachInternetGateway",
        "ec2:ModifyVpcAttribute", "ec2:ModifySubnetAttribute", "ec2:AuthorizeSecurityGroupIngress",
        "ec2:AuthorizeSecurityGroupEgress", "ec2:RevokeSecurityGroupIngress", "ec2:RevokeSecurityGroupEgress",
        "ec2:ModifySecurityGroupRules", "ec2:UpdateSecurityGroupRuleDescriptionsIngress",
        "ec2:UpdateSecurityGroupRuleDescriptionsEgress", "ec2:DeleteVpc", "ec2:DeleteSubnet", "ec2:DeleteInternetGateway",
        "ec2:DeleteNatGateway", "ec2:DeleteRouteTable", "ec2:DeleteSecurityGroup", "ec2:ReleaseAddress",
        "ec2:DisassociateAddress", "ec2:CreateTags", "ec2:DeleteTags",
        "ec2:ValidateSecurityGroupQuotasForInterface", "ec2:GetSecurityGroupsForVpc", # the load balancer asks for these
      ]
      Resource  = "arn:aws:ec2:${a.region}:*/*"
      Condition = { StringEquals = { "aws:ResourceTag/Project" = local.name, "aws:ResourceTag/Environment" = e } }
    },
    {
      Sid    = "TagWhileMaking"
      Effect = "Allow"
      Action = "ec2:CreateTags"
      # only in the call that makes the part, so nobody can tag another environment's part as their own
      Resource = "arn:aws:ec2:${a.region}:*/*"
      Condition = { StringEquals = { "ec2:CreateAction" = [
        "CreateVpc", "CreateSubnet", "CreateInternetGateway", "CreateNatGateway", "CreateRouteTable", "AllocateAddress",
        "CreateSecurityGroup", "AuthorizeSecurityGroupIngress", "AuthorizeSecurityGroupEgress",
      ] } }
    },
  ] }

  # Even an approved production release cannot delete data. A person with admin rights does that, by hand.
  keep_data = [{
    Sid    = "NeverDeleteData"
    Effect = "Deny"
    Action = [
      "rds:DeleteDBInstance", "rds:DeleteDBInstanceAutomatedBackup", "rds:DeleteDBSnapshot", "s3:DeleteBucket",
      "s3:DeleteObjectVersion", "secretsmanager:DeleteSecret", "elasticloadbalancing:DeleteLoadBalancer",
      "ecs:DeleteCluster", "ecs:DeleteService", "logs:DeleteLogGroup", "ec2:DeleteVpc",
    ]
    Resource = "*"
    }, {
    Sid      = "NeverDeleteFiles"
    Effect   = "Deny"
    Action   = "s3:DeleteObject"
    Resource = "${local.arn["production"].files}/*"
  }]
}
