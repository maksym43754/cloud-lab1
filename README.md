# Lab 1: Cloud deployment (Azure)

REST API на FastAPI, який зберігає нотатки в PostgreSQL.

- Публічна адреса: https://ca-labapp-v2nnh.kindglacier-0401b9fd.switzerlandnorth.azurecontainerapps.io
- Swagger: https://ca-labapp-v2nnh.kindglacier-0401b9fd.switzerlandnorth.azurecontainerapps.io/docs

## Ендпоінти
- `GET /` — перевірка підключення до бази
- `GET /health` — health check
- `POST /notes` — додати нотатку (`{"text": "..."}`)
- `GET /notes` — список нотаток

## Стек
Docker, Terraform, Azure (Container Apps, PostgreSQL Flexible Server,
Container Registry), GitHub Actions (OIDC).

## Структура
- `app/` — код застосунку і Dockerfile
- `compose.yaml` — локальний запуск (застосунок + Postgres)
- `terraform/` — вся інфраструктура
- `.github/workflows/deploy.yml` — CI/CD
- `lab3/` — лабораторна робота 3 (IoT-конвеєр на serverless), див. lab3/README.md

## Локальний запуск
1. Створити `.env` з рядком `DB_PASSWORD=...`
2. `docker compose up -d --build`
3. Застосунок: http://localhost:8000

## Розгортання
1. Створити `terraform/terraform.tfvars` з `location`, `db_admin_password`, `github_repo`.
2. `cd terraform && terraform init && terraform apply`
3. Образ збирає GitHub Actions (ACR Tasks заблоковані на студентській підписці),
   тож перший запуск workflow потрібен до створення Container App.

## CI/CD
Push у `main` → збірка образу → push у ACR з тегом = хеш коміту → оновлення Container App.
Автентифікація в Azure через OIDC, ключів доступу немає.

## Мережа
База в приватній підмережі без публічного доступу. NSG бази дозволяє порт 5432
лише з підмережі застосунку.

## Що не виконано
Завдання 4 (Application Gateway) не виконано: застосунок доступний напряму через ingress Container Apps.
