# A mail when the month's cost is heading over the limit. "account" counts the whole AWS account. "project" counts only
# this project, but stays silent until someone switches on the Project tag under Billing > Cost allocation tags.

resource "aws_budgets_budget" "this" {
  name         = local.id
  budget_type  = "COST"
  limit_amount = tostring(local.env.monthly_limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "cost_filter" {
    for_each = try(local.env.cost_scope, "account") == "project" ? [1] : []
    content {
      name   = "TagKeyValue"
      values = [format("user:Project$%s", local.settings.name)]
    }
  }

  dynamic "notification" {
    for_each = { ACTUAL = 80, FORECASTED = 100 }
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.key
      subscriber_email_addresses = local.env.alert_emails
    }
  }
}
