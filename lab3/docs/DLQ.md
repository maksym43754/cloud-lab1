# Dead-letter черга

## Налаштування

У Terraform для черги `measurements` задано `max_delivery_count = 3`. Якщо функція `process_measurement` тричі
поспіль не змогла обробити повідомлення (кидає виняток), Service Bus переносить його в під-чергу
`measurements/$deadletterqueue` замість повторення без кінця або втрати.

## Демонстрація

Для демонстрації надсилається повідомлення `{"broken": true}`. Воно проходить повз `ingest` (пише напряму в чергу),
але не проходить валідацію в `process_measurement`. Одночасно працює емулятор, щоб показати, що обробка решти
повідомлень не зупиняється. Скрипт `tools/send_bad_message.py`.

Команди (Azure Cloud Shell):

```bash
pip install --user -r lab3/tools/requirements.txt
export SB_CONN=$(az servicebus namespace authorization-rule keys list -g rg-iot-5y2s9 \
  --namespace-name sb-iot-5y2s9 -n RootManageSharedAccessKey --query primaryConnectionString -o tsv)
python3 lab3/tools/send_bad_message.py
sleep 90
python3 lab3/tools/send_bad_message.py dlq
az servicebus queue show -g rg-iot-5y2s9 --namespace-name sb-iot-5y2s9 -n measurements \
  --query countDetails
```

Результат демонстрації (вивід `dlq`, лічильник `deadLetterMessageCount` і журнал функції) показано нижче.

![Повідомлення в черзі недоставлених](img/dlq-result.png)

![Журнал функції: три невдалі спроби і далі обробка решти повідомлень](img/dlq-function-log.png)

У журналі `process_measurement` видно три помилки валідації для цього повідомлення, після чого воно
з'являється в dead-letter черзі з причиною `MaxDeliveryCountExceeded`. Повідомлення емулятора в цей час
оброблялися без пауз.

## Хто розбирає

Відповідальна людина або сервіс моніторингу: стежить за довжиною DLQ (алерт на `DeadletteredMessages`),
розбирає причину, виправляє дані чи код і за потреби повторно відправляє повідомлення в основну чергу
або видаляє його. Повідомлення в DLQ зберігається, доки його не заберуть, тому чергу не можна ігнорувати.

## Що сталося під час розробки

Dead-letter черга спрацювала і без навмисного тесту. Спочатку приймач клав у чергу повідомлення з координатами
в одному форматі, а обробник перевіряв їх за іншим, тому відхиляв усі: після трьох спроб повідомлення
опинялися в dead-letter черзі, а нічого не зникало безслідно. Після виправлення формату і роботи зі
з'єднанням до бази кількість відхилених повідомлень різко впала.
