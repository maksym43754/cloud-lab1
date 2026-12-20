# ---------------- Лаба 2: панель моніторингу і сповіщення ----------------

locals {
  app_id = azurerm_container_app.api.id
  ws_id  = azurerm_log_analytics_workspace.logs.id

  chart_vis = {
    chartType = 2 # лінійний графік
    legendVisualization = {
      isVisible = true, position = 2, hideSubtitle = false
    }
    axisVisualization = {
      x = { isVisible = true, axisType = 2 }
      y = { isVisible = true, axisType = 1 }
    }
  }

  # aggregationType: 1 Sum, 3 Max, 4 Avg
  chart_parts = {
    replicas = {
      title = "Кількість екземплярів (Replicas)"
      metrics = [
        { name = "Replicas", agg = 3, display = "Replica Count (max)" },
        { name = "Replicas", agg = 4, display = "Replica Count (avg)" },
      ]
      filters = []
    }
    cpu = {
      title = "Завантаження процесора, % від ліміту (CpuPercentage)"
      metrics = [
        { name = "CpuPercentage", agg = 4, display = "CPU % (avg)" },
        { name = "CpuPercentage", agg = 3, display = "CPU % (max)" },
      ]
      filters = []
    }
    requests = {
      title = "Запити за хвилину (Requests)"
      metrics = [
        { name = "Requests", agg = 1, display = "Requests" },
      ]
      filters = []
    }
    errors = {
      title = "Відповіді 5xx (Requests, statusCodeCategory = 5xx)"
      metrics = [
        { name = "Requests", agg = 1, display = "Requests 5xx" },
      ]
      filters = [{ key = "statusCodeCategory", operator = 0, values = ["5xx"] }]
    }
  }

  chart_positions = {
    replicas = { x = 0, y = 0, colSpan = 6, rowSpan = 4 }
    cpu      = { x = 6, y = 0, colSpan = 6, rowSpan = 4 }
    requests = { x = 0, y = 4, colSpan = 6, rowSpan = 4 }
    errors   = { x = 0, y = 8, colSpan = 6, rowSpan = 4 }
  }

  p95_query = <<-KQL
    ContainerAppConsoleLogs_CL
    | where TimeGenerated > ago(3h)
    | where Log_s startswith '{"evt"'
    | extend j = parse_json(Log_s)
    | summarize p95_ms = percentile(todouble(j.ms), 95) by bin(TimeGenerated, 1m)
    | order by TimeGenerated asc
  KQL

  metric_parts = [
    for k, c in local.chart_parts : {
      position = local.chart_positions[k]
      metadata = {
        type = "Extension/HubsExtension/PartType/MonitorChartPart"
        inputs = [
          {
            name = "options"
            value = {
              chart = {
                metrics = [
                  for m in c.metrics : {
                    resourceMetadata    = { id = local.app_id }
                    name                = m.name
                    aggregationType     = m.agg
                    namespace           = "microsoft.app/containerapps"
                    metricVisualization = { displayName = m.display }
                  }
                ]
                title         = c.title
                titleKind     = 2
                visualization = local.chart_vis
                filterCollection = {
                  filters = [
                    for f in c.filters : {
                      key      = f.key
                      operator = f.operator
                      values   = f.values
                    }
                  ]
                }
                timespan = {
                  relative    = { duration = 7200000 }
                  showUTCTime = true
                }
              }
            }
          },
        ]
      }
    }
  ]

  p95_part = {
    position = { x = 6, y = 4, colSpan = 6, rowSpan = 4 }
    metadata = {
      type = "Extension/Microsoft_OperationsManagementSuite_Workspace/PartType/LogsDashboardPart"
      inputs = [
        { name = "resourceTypeMode", isOptional = true },
        { name = "ComponentId", isOptional = true },
        { name = "Scope", value = { resourceIds = [local.ws_id] }, isOptional = true },
        { name = "PartId", value = "11111111-2222-4333-8444-555555555555", isOptional = true },
        { name = "Version", value = "2.0", isOptional = true },
        { name = "TimeRange", value = "PT3H", isOptional = true },
        { name = "DashboardId", isOptional = true },
        { name = "DraftRequestParameters", value = { scope = "hierarchy" }, isOptional = true },
        { name = "Query", value = local.p95_query, isOptional = true },
        { name = "ControlType", value = "FrameControlChart", isOptional = true },
        { name = "SpecificChart", value = "Line", isOptional = true },
        { name = "PartTitle", value = "Латентність p95, мс (з журналів застосунку)", isOptional = true },
        { name = "PartSubTitle", value = "Log Analytics", isOptional = true },
        {
          name = "Dimensions"
          value = {
            xAxis       = { name = "TimeGenerated", type = "datetime" }
            yAxis       = [{ name = "p95_ms", type = "real" }]
            splitBy     = []
            aggregation = "Sum"
          }
          isOptional = true
        },
        { name = "LegendOptions", value = { isEnabled = true, position = "Bottom" }, isOptional = true },
        { name = "IsQueryContainTimeRange", value = false, isOptional = true },
      ]
    }
  }

  note_part = {
    position = { x = 6, y = 8, colSpan = 6, rowSpan = 4 }
    metadata = {
      type   = "Extension/HubsExtension/PartType/MarkdownPart"
      inputs = []
      settings = {
        content = {
          settings = {
            title    = "Пояснення"
            subtitle = ""
            content  = "Політика масштабування: мінімум ${var.min_replicas}, максимум ${var.max_replicas} екземплярів, ціль ${var.concurrent_requests} одночасних запитів на екземпляр. Azure Monitor показує лише фактичну кількість екземплярів (Replicas), бажана кількість визначається політикою. Латентність p95 рахується в Log Analytics із журналів застосунку, бо платформа не віддає перцентилі."
          }
        }
      }
    }
  }

  all_parts = concat(local.metric_parts, [local.p95_part, local.note_part])
}

resource "azurerm_portal_dashboard" "main" {
  name                = "dash-${var.prefix}-${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location

  tags = {
    "hidden-title" = "Лаба 2: масштабування і моніторинг"
  }

  dashboard_properties = jsonencode({
    lenses = {
      "0" = {
        order = 0
        parts = { for i, p in local.all_parts : tostring(i) => p }
      }
    }
    metadata = {
      model = {
        timeRange = {
          type  = "MsPortalFx.Composition.Configuration.ValueTypes.TimeRange"
          value = { relative = { duration = 2, timeUnit = 1 } }
        }
      }
    }
  })
}

# ---------------- Сповіщення на email ----------------

resource "azurerm_monitor_action_group" "email" {
  name                = "ag-${var.prefix}-${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.main.name
  short_name          = "labalert"

  email_receiver {
    name                    = "owner"
    email_address           = var.alert_email
    use_common_alert_schema = true
  }
}

# Тривога: масштабування вперлося в максимум екземплярів.
# auto_mitigate = true означає, що при поверненні до норми надійде другий лист.
resource "azurerm_monitor_metric_alert" "max_replicas" {
  name                = "alert-max-replicas-${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.api.id]
  description         = "Досягнуто максимальної кількості екземплярів застосунку"
  severity            = 2
  frequency           = "PT1M"
  window_size         = "PT1M"
  auto_mitigate       = true

  criteria {
    metric_namespace = "Microsoft.App/containerApps"
    metric_name      = "Replicas"
    aggregation      = "Maximum"
    operator         = "GreaterThanOrEqual"
    threshold        = var.max_replicas
  }

  action {
    action_group_id = azurerm_monitor_action_group.email.id
  }
}
