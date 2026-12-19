# Дані

## Схема

Одна таблиця `measurements` з полем `sensor_type`:

```sql
CREATE TABLE measurements (
    sensor_id    TEXT NOT NULL,
    sensor_type  TEXT NOT NULL,
    value        DOUBLE PRECISION NOT NULL,
    unit         TEXT NOT NULL,
    lat          DOUBLE PRECISION NOT NULL,
    lon          DOUBLE PRECISION NOT NULL,
    measured_at  TIMESTAMPTZ NOT NULL,
    delta        DOUBLE PRECISION,
    is_anomaly   BOOLEAN NOT NULL DEFAULT FALSE,
    notes        TEXT NOT NULL DEFAULT '',
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (sensor_id, measured_at)
);
CREATE INDEX idx_meas_sensor_time ON measurements (sensor_id, measured_at DESC);
```

**Одна таблиця чи по одній на тип.** Усі типи мають однакову структуру (значення, одиниця, координати, час),
тому одна таблиця простіша: один запит історії, одна міграція, легко додати новий тип датчика.
Окремі таблиці потрібні, якщо в типів різні набори полів або різні вимоги до зберігання; у нас цього немає.
Недолік однієї таблиці - змішані дані різних типів, що не критично завдяки індексу за `sensor_id`.

**Індекс.** Запит історії - «датчик + діапазон часу, найновіші першими», саме його обслуговує індекс
`(sensor_id, measured_at DESC)`. Первинний ключ `(sensor_id, measured_at)` ще й забезпечує ідемпотентність.

## Запит історії

```bash
curl "https://func-iot-5y2s9.azurewebsites.net/sensors/temp-001/history?from=2026-12-19T00:00:00Z&to=2026-12-20T00:00:00Z&limit=2"
```

Відповідь (масив у зворотному хронологічному порядку):

```json
[
  {"sensor_id": "temp-001", "sensor_type": "temperature", "value": 22.89, "unit": "C",
   "location": {"lat": 49.8397, "lon": 24.0297}, "measured_at": "2026-12-19T14:35:06.385000+00:00",
   "delta": 0.64, "is_anomaly": false, "notes": ""},
  {"sensor_id": "temp-001", "sensor_type": "temperature", "value": 22.25, "unit": "C",
   "location": {"lat": 49.8397, "lon": 24.0297}, "measured_at": "2026-12-19T14:35:05.834000+00:00",
   "delta": -1.11, "is_anomaly": false, "notes": ""}
]
```

## Підключення функції до бази і ліміт з'єднань

Параметри підключення (хост, ім'я бази, користувач, пароль) передаються функції змінними середовища,
які задає Terraform (`app_settings`), у репозиторії їх немає. У коді функція тримає одне з'єднання на процес
і перевикористовує його між викликами; зламане з'єднання скидається.
Обмеження: кожен екземпляр функції - окремий процес зі своїм з'єднанням, а при навантаженні платформа
запускає багато екземплярів. Реляційна база має обмежену кількість одночасних з'єднань
(кожне - окремий процес на сервері), тому сплеск екземплярів може вичерпати ліміт. Рішення: перевикористання
з'єднань, обмеження паралелізму (`maxConcurrentCalls` у `host.json`), пул з'єднань між функціями і базою (PgBouncer).
