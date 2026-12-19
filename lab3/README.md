# Lab 3: IoT-конвеєр на serverless (Azure)

Емулятор датчиків надсилає вимірювання на HTTP-функцію, та кладе їх у чергу Service Bus. Друга функція бере повідомлення з черги, обробляє і пише в PostgreSQL. Третя функція повертає історію вимірювань датчика.

- Публічна адреса приймача: https://func-iot-5y2s9.azurewebsites.net/measurements (POST, заголовок x-api-key)
- Історія вимірювань: https://func-iot-5y2s9.azurewebsites.net/sensors/{sensor_id}/history?from=&to=&limit=

## Архітектура

емулятор -> функція ingest -> черга measurements (Service Bus) -> функція process_measurement -> PostgreSQL -> функція history

Докладно: docs/ARCHITECTURE.md

## Структура
- emulator/ - емулятор датчиків (Dockerfile, інструкція запуску)
- functions/ - код Azure Functions на Python
- terraform/ - уся інфраструктура
- docs/ - ARCHITECTURE, INGEST, PROCESSING, DATA, DLQ
- tools/ - скрипт для демонстрації dead-letter черги

## Розгортання
Інфраструктура створюється Terraform, код функцій публікується окремою командою.

```bash
cd lab3/terraform
cat > terraform.tfvars <<'EOT'
db_admin_password = "..."
api_key           = "..."
EOT
terraform init && terraform apply

cd ../functions
func azure functionapp publish $(cd ../terraform && terraform output -raw function_app_name) --python
```

terraform.tfvars у репозиторій не потрапляє. Функції працюють на плані Flex Consumption, бо квота плану Consumption на студентській підписці дорівнює нулю.

## Запуск емулятора
```bash
cd lab3/emulator
pip install -r requirements.txt
API_URL=https://func-iot-5y2s9.azurewebsites.net/measurements API_KEY=<ключ> DURATION_SECONDS=300 python emulator.py
```

## Відхилення від методички
Код функцій публікується окремою командою func azure functionapp publish, а не через Terraform, бо Terraform створює застосунок функцій, але не завантажує в нього код. Бонусні завдання 6 і 7 (нереляційна база, бінарні дані) не виконано.
