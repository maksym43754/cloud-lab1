"""Демонстрація dead-letter черги (бонусне завдання 5).

  python send_bad_message.py          кладе в чергу навмисно некоректне повідомлення
  python send_bad_message.py dlq      показує повідомлення в черзі недоставлених

Рядок підключення береться зі змінної середовища SB_CONN.
"""
import json
import os
import sys

from azure.servicebus import ServiceBusClient, ServiceBusMessage, ServiceBusSubQueue

QUEUE = "measurements"

with ServiceBusClient.from_connection_string(os.environ["SB_CONN"]) as client:
    if len(sys.argv) > 1 and sys.argv[1] == "dlq":
        with client.get_queue_receiver(QUEUE, sub_queue=ServiceBusSubQueue.DEAD_LETTER,
                                       max_wait_time=5) as receiver:
            messages = receiver.peek_messages(max_message_count=10)
            print(f"У черзі недоставлених повідомлень: {len(messages)}")
            for m in messages:
                print("причина:", m.dead_letter_reason, "|", m.dead_letter_error_description)
                print("тіло:", str(m))
    else:
        with client.get_queue_sender(QUEUE) as sender:
            sender.send_messages(ServiceBusMessage(json.dumps({"broken": True})))
        print("Некоректне повідомлення надіслано в чергу", QUEUE)
