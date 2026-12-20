# Лабораторні 1 і 2: хмарне розгортання, масштабування, моніторинг, кеш (Azure)

REST API на FastAPI, який зберігає нотатки в PostgreSQL.

- Публічна адреса (Application Gateway): http://labapp-v2nnh.switzerlandnorth.cloudapp.azure.com
- Swagger: http://labapp-v2nnh.switzerlandnorth.cloudapp.azure.com/docs

## Ендпоінти
- `GET /` перевірка підключення до бази
- `GET /health` health check
- `POST /notes` додати нотатку (`{"text": "...", "author": "..."}`)
- `GET /notes?limit=20&offset=0` список нотаток, найновіші першими
- `GET /notes/{id}` одна нотатка
- `GET /authors/{author}` дані автора: кількість нотаток і час останньої

## Стек
Docker, Terraform, Azure (Container Apps, PostgreSQL Flexible Server, Container Registry,
Application Gateway, Azure Monitor, Log Analytics), GitHub Actions (OIDC), Locust.

## Структура
- `app/` код застосунку і Dockerfile
- `compose.yaml` локальний запуск (застосунок + Postgres, дані в volume)
- `terraform/` уся інфраструктура: `main.tf` (мережа, база, реєстр, Container App, OIDC), `appgw.tf` (балансувальник), `monitoring.tf` (панель і сповіщення)
- `.github/workflows/deploy.yml` CI/CD
- `loadtest/` сценарій навантаження (лаба 2), див. `loadtest/README.md`
- `docs/` документи лаби 2: `AUTOSCALING.md`, `LOADTEST.md`, `ALERTS.md`, `CACHE.md`
- `lab3/` лабораторна 3 (IoT-конвеєр на serverless), див. `lab3/README.md`

## Локальний запуск
1. Створити `.env` з рядком `DB_PASSWORD=...`
2. `docker compose up -d --build`
3. Застосунок: http://localhost:8000

Кеш списку нотаток вмикається змінною `CACHE_TTL_SECONDS` (0 вимикає).

## Розгортання
1. Створити `terraform/terraform.tfvars` з `location`, `db_admin_password`, `github_repo`, `alert_email`.
2. `cd terraform && terraform init && terraform apply`
3. Образ збирає GitHub Actions (ACR Tasks заблоковані на студентській підписці),
   тож перший запуск workflow потрібен до створення Container App.

## CI/CD
Push у `main` → збірка образу → push у ACR з тегом = хеш коміту → оновлення Container App.
Автентифікація в Azure через OIDC, ключів доступу немає.

## Мережа
База в приватній підмережі без публічного доступу. NSG бази дозволяє порт 5432 лише з підмережі застосунку.
Середовище Container Apps внутрішнє, з інтернету видно лише Application Gateway, який перевіряє `/health`.

## Масштабування, моніторинг, кеш (лаба 2)
Container App масштабується від 1 до 3 екземплярів за кількістю одночасних запитів на екземпляр (ціль 30).
Панель моніторингу і сповіщення на email описані в `terraform/monitoring.tf`. Список нотаток можна кешувати
в пам'яті процесу з терміном дії в секундах. Подробиці й результати вимірювань у `docs/`.

## Відхилення від методички
- Правило NSG бази дозволяє підключення від підмережі застосунку, а не від security group. Контейнери Container Apps
  працюють у керованій інфраструктурі без мережевого інтерфейсу, до якого можна прив'язати application security group.
- Образ збирає GitHub Actions, а не `az acr build`, бо ACR Tasks заборонені на студентській підписці.
  Тому перший образ потрібно опублікувати до першого `terraform apply`.
- Azure Monitor не має метрики бажаної кількості екземплярів, тому на панелі лише фактична кількість.
  Латентність p95 рахується в Log Analytics із журналів застосунку, бо платформа не віддає перцентилі.
- Кеш у пам'яті процесу замість Redis (дозволено умовою лаби 2, недоліки описано в `docs/CACHE.md`).
- Бонусні завдання лабораторних 1 і 2 (автентифікація, черга, ідемпотентність, розклад) не виконувалися.
  Моніторинг (бонус 7 лаби 1) і Swagger (бонус 8) покриті лабою 2 і `/docs`.
