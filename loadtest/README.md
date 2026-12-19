# Навантажувальний тест (Locust)

Сценарій `locustfile.py` імітує профіль "мало записів, багато читань". Віртуальний користувач
у циклі робить один запис (`POST /notes`) і дев'ять читань: чотири рази список, три рази нотатка
за id (перша з них щойно створена), два рази дані автора (`GET /authors/{name}`).

Фази (разом 10 хвилин): наростання 3 хвилини, стале навантаження 5 хвилин, спад 2 хвилини.

## Встановлення і запуск (Azure Cloud Shell)

```bash
pip install --user -r loadtest/requirements.txt
cd ~/cloud-lab1/terraform
HOST=$(terraform output -raw app_url) USERS=150 ../loadtest/run.sh nocache
```

Параметри: `USERS` кількість користувачів на сталій фазі, `WAIT_MIN` і `WAIT_MAX` пауза між діями
(за замовчуванням 0.05 і 0.15 с). Результати пишуться в `loadtest/results/` (csv, html, час старту і кінця).
