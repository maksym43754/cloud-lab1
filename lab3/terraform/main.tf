terraform {
  required_version = ">= 1.5.0"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

# subscription_id береться зі змінної середовища ARM_SUBSCRIPTION_ID
provider "azurerm" {
  features {}
  resource_provider_registrations = "none"
}

variable "location" {
  type    = string
  default = "switzerlandnorth"
}

variable "prefix" {
  type    = string
  default = "iot"
}

variable "db_admin_user" {
  type    = string
  default = "pgadmin"
}

variable "db_admin_password" {
  type      = string
  sensitive = true
}

variable "api_key" {
  type        = string
  sensitive   = true
  description = "Ключ доступу для заголовка x-api-key"
}

resource "random_string" "suffix" {
  length  = 5
  special = false
  upper   = false
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${var.prefix}-${random_string.suffix.result}"
  location = var.location
}

# ---------------- Черга повідомлень ----------------

resource "azurerm_servicebus_namespace" "sb" {
  name                = "sb-${var.prefix}-${random_string.suffix.result}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "Standard"
}

resource "azurerm_servicebus_queue" "measurements" {
  name         = "measurements"
  namespace_id = azurerm_servicebus_namespace.sb.id

  # після 3 невдалих спроб повідомлення переходить у чергу недоставлених (DLQ)
  max_delivery_count = 3
  lock_duration      = "PT1M"
}

# ---------------- Логи ----------------

resource "azurerm_log_analytics_workspace" "logs" {
  name                = "log-${var.prefix}-${random_string.suffix.result}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
}

resource "azurerm_application_insights" "ai" {
  name                = "appi-${var.prefix}-${random_string.suffix.result}"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  workspace_id        = azurerm_log_analytics_workspace.logs.id
  application_type    = "web"
}

# ---------------- Реляційна база (публічна, лише для функцій) ----------------

resource "azurerm_postgresql_flexible_server" "db" {
  name                          = "psql-${var.prefix}-${random_string.suffix.result}"
  resource_group_name           = azurerm_resource_group.main.name
  location                      = azurerm_resource_group.main.location
  version                       = "15"
  administrator_login           = var.db_admin_user
  administrator_password        = var.db_admin_password
  sku_name                      = "B_Standard_B2s"
  storage_mb                    = 32768
  backup_retention_days         = 7
  public_network_access_enabled = true

  lifecycle {
    ignore_changes = [zone]
  }
}

# 0.0.0.0 - спеціальне правило Azure: дозволити доступ сервісам Azure (функціям)
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure" {
  name             = "allow-azure-services"
  server_id        = azurerm_postgresql_flexible_server.db.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

resource "azurerm_postgresql_flexible_server_database" "iot" {
  name      = "iotdb"
  server_id = azurerm_postgresql_flexible_server.db.id
  collation = "en_US.utf8"
  charset   = "UTF8"
}

# ---------------- Функції (Flex Consumption) ----------------

resource "azurerm_storage_account" "func" {
  name                     = "st${var.prefix}${random_string.suffix.result}"
  resource_group_name      = azurerm_resource_group.main.name
  location                 = azurerm_resource_group.main.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
}

resource "azurerm_storage_container" "deploy" {
  name                  = "app-package"
  storage_account_id    = azurerm_storage_account.func.id
  container_access_type = "private"
}

resource "azurerm_service_plan" "func" {
  name                = "plan-${var.prefix}-${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  os_type             = "Linux"
  sku_name            = "FC1" # Flex Consumption: оплата за виклик
}

resource "azurerm_function_app_flex_consumption" "func" {
  name                = "func-${var.prefix}-${random_string.suffix.result}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  service_plan_id     = azurerm_service_plan.func.id

  storage_container_type      = "blobContainer"
  storage_container_endpoint  = "${azurerm_storage_account.func.primary_blob_endpoint}${azurerm_storage_container.deploy.name}"
  storage_authentication_type = "StorageAccountConnectionString"
  storage_access_key          = azurerm_storage_account.func.primary_access_key

  runtime_name           = "python"
  runtime_version        = "3.11"
  maximum_instance_count = 10
  instance_memory_in_mb  = 2048

  site_config {
    application_insights_connection_string = azurerm_application_insights.ai.connection_string
  }

  app_settings = {
    ServiceBusConnection = azurerm_servicebus_namespace.sb.default_primary_connection_string
    INGEST_API_KEY       = var.api_key
    DB_HOST              = azurerm_postgresql_flexible_server.db.fqdn
    DB_NAME              = azurerm_postgresql_flexible_server_database.iot.name
    DB_USER              = var.db_admin_user
    DB_PASSWORD          = var.db_admin_password
  }

  depends_on = [azurerm_postgresql_flexible_server_firewall_rule.azure]
}

# ---------------- Outputs ----------------

output "resource_group_name" {
  value = azurerm_resource_group.main.name
}

output "function_app_name" {
  value = azurerm_function_app_flex_consumption.func.name
}

output "ingest_url" {
  value = "https://${azurerm_function_app_flex_consumption.func.default_hostname}/measurements"
}

output "history_url_example" {
  value = "https://${azurerm_function_app_flex_consumption.func.default_hostname}/sensors/temp-001/history?limit=10"
}

output "servicebus_namespace" {
  value = azurerm_servicebus_namespace.sb.name
}
