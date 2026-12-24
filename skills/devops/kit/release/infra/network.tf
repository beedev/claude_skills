# A private network of our own, or a place in the customer's (environments.<env>.network in settings.json).

locals {
  given = try(local.env.network, null)
  own   = local.given == null ? 1 : 0
  zones = slice(data.aws_availability_zones.this.names, 0, 2)
  cidr  = try(local.env.cidr, "10.60.0.0/16")

  vpc_id          = local.own == 1 ? aws_vpc.this[0].id : local.given.vpc_id
  public_subnets  = local.own == 1 ? aws_subnet.public[*].id : local.given.public_subnets
  private_subnets = local.own == 1 ? aws_subnet.private[*].id : local.given.private_subnets
  # the addresses our own containers go out with: the key-flow test must reach the load balancer from them
  egress_cidrs = local.own == 1 ? ["${aws_eip.nat[0].public_ip}/32"] : local.given.egress_cidrs
}

resource "aws_vpc" "this" {
  count                = local.own
  cidr_block           = local.cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = local.id }
}

resource "aws_internet_gateway" "this" {
  count  = local.own
  vpc_id = aws_vpc.this[0].id
  tags   = { Name = local.id }
}

resource "aws_subnet" "public" {
  count             = local.own * 2
  vpc_id            = aws_vpc.this[0].id
  availability_zone = local.zones[count.index]
  cidr_block        = cidrsubnet(local.cidr, 4, count.index)
  tags              = { Name = "${local.id}-public-${count.index + 1}" }
}

resource "aws_subnet" "private" {
  count             = local.own * 2
  vpc_id            = aws_vpc.this[0].id
  availability_zone = local.zones[count.index]
  cidr_block        = cidrsubnet(local.cidr, 4, count.index + 8)
  tags              = { Name = "${local.id}-private-${count.index + 1}" }
}

# One NAT gateway, not one per zone: it halves the fixed cost. If its zone fails, running copies keep serving, but
# they cannot call outside services until it is back.
resource "aws_eip" "nat" {
  count  = local.own
  domain = "vpc"
  tags   = { Name = "${local.id}-nat" }
}

resource "aws_nat_gateway" "this" {
  count         = local.own
  allocation_id = aws_eip.nat[0].id
  subnet_id     = aws_subnet.public[0].id
  tags          = { Name = local.id }
  depends_on    = [aws_internet_gateway.this]
}

resource "aws_route_table" "public" {
  count  = local.own
  vpc_id = aws_vpc.this[0].id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this[0].id
  }
  tags = { Name = "${local.id}-public" }
}

resource "aws_route_table" "private" {
  count  = local.own
  vpc_id = aws_vpc.this[0].id
  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.this[0].id
  }
  tags = { Name = "${local.id}-private" }
}

resource "aws_route_table_association" "public" {
  count          = local.own * 2
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public[0].id
}

resource "aws_route_table_association" "private" {
  count          = local.own * 2
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private[0].id
}

# --- who may talk to whom: people -> load balancer -> app -> database ------------------------------------------

resource "aws_security_group" "lb" {
  name        = "${local.id}-lb"
  description = "The load balancer: HTTPS from the listed addresses only"
  vpc_id      = local.vpc_id
  tags        = { Name = "${local.id}-lb" }

  lifecycle {
    # The test environment has a stand-in login. Open to everyone, anyone could walk in.
    precondition {
      condition     = local.is_prod || (length(local.env.allowed_cidrs) > 0 && alltrue([for c in local.env.allowed_cidrs : tonumber(split("/", c)[1]) >= 16]))
      error_message = "The test environment must list the customer's own addresses in allowed_cidrs, none wider than /16. It cannot be open to everyone."
    }
  }
}

resource "aws_vpc_security_group_ingress_rule" "lb_people" {
  for_each          = toset(local.env.allowed_cidrs)
  security_group_id = aws_security_group.lb.id
  description       = "HTTPS from a listed address"
  cidr_ipv4         = each.value
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_ingress_rule" "lb_own_tests" {
  count             = local.is_prod ? 0 : length(local.own == 1 ? [1] : local.given.egress_cidrs)
  security_group_id = aws_security_group.lb.id
  description       = "HTTPS from the key-flow test, which runs in our own network"
  cidr_ipv4         = local.egress_cidrs[count.index]
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "lb_to_app" {
  security_group_id            = aws_security_group.lb.id
  description                  = "To the app only"
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = local.backend.port
  to_port                      = local.backend.port
}

resource "aws_security_group" "app" {
  name        = "${local.id}-app"
  description = "The app: only from the load balancer"
  vpc_id      = local.vpc_id
  tags        = { Name = "${local.id}-app" }
}

resource "aws_vpc_security_group_ingress_rule" "app_from_lb" {
  security_group_id            = aws_security_group.app.id
  description                  = "From the load balancer"
  referenced_security_group_id = aws_security_group.lb.id
  ip_protocol                  = "tcp"
  from_port                    = local.backend.port
  to_port                      = local.backend.port
}

# The app must reach AWS (images, secrets, logs, files) and outside services over HTTPS.
#trivy:ignore:AVD-AWS-0104
resource "aws_vpc_security_group_egress_rule" "app_out" {
  for_each          = toset([for p in try(local.backend.outbound_ports, [443]) : tostring(p)])
  security_group_id = aws_security_group.app.id
  description       = "Outside services"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = tonumber(each.value)
  to_port           = tonumber(each.value)
}

resource "aws_vpc_security_group_egress_rule" "app_to_db" {
  security_group_id            = aws_security_group.app.id
  description                  = "To the database"
  referenced_security_group_id = aws_security_group.db.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

resource "aws_security_group" "db" {
  name        = "${local.id}-db"
  description = "The database: only from the app"
  vpc_id      = local.vpc_id
  tags        = { Name = "${local.id}-db" }
}

resource "aws_vpc_security_group_ingress_rule" "db_from_app" {
  security_group_id            = aws_security_group.db.id
  description                  = "From the app"
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
