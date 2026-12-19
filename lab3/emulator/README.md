# Емулятор датчиків

Три датчики (температура `temp-001`, вологість `hum-001`, освітленість `light-001`),
кожен у власному потоці зі своєю частотою надсилання.

## Конфігурація (змінні середовища)

| Змінна | Значення за замовчуванням | Опис |
|---|---|---|
| `API_URL` | `http://localhost:8080/measurements` | адреса приймача |
| `API_KEY` | порожньо | ключ доступу (заголовок `x-api-key`) |
| `DURATION_SECONDS` | `300` | скільки працювати |
| `TEMP_INTERVAL_MS` | `50` | інтервал датчика температури, 20..100 мс |
| `HUMIDITY_INTERVAL_MS` | `70` | інтервал датчика вологості, 20..100 мс |
| `LIGHT_INTERVAL_MS` | `100` | інтервал датчика освітленості, 20..100 мс |

## Запуск

```bash
pip install -r requirements.txt
API_URL=https://<адреса>/measurements API_KEY=<ключ> DURATION_SECONDS=300 python emulator.py
```

У Docker:

```bash
docker build -t iot-emulator .
docker run --rm -e API_URL=https://<адреса>/measurements -e API_KEY=<ключ> iot-emulator
```

Кожні 5 секунд у журнал пишеться кількість надісланих повідомлень і помилок.
Приблизно 1% значень - навмисні викиди, щоб обробка мала що позначати як аномалію.
