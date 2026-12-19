"""Емулятор IoT-датчиків: температура, вологість, освітленість.

Конфігурація - змінні середовища (див. README.md):
  API_URL, API_KEY, DURATION_SECONDS,
  TEMP_INTERVAL_MS, HUMIDITY_INTERVAL_MS, LIGHT_INTERVAL_MS  (20..100)
"""
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone

import requests

API_URL = os.getenv("API_URL", "http://localhost:8080/measurements")
API_KEY = os.getenv("API_KEY", "")
DURATION = float(os.getenv("DURATION_SECONDS", "300"))

SENSORS = [
    {
        "sensor_id": "temp-001", "sensor_type": "temperature", "unit": "C",
        "interval_ms": int(os.getenv("TEMP_INTERVAL_MS", "50")),
        "lat": 49.8397, "lon": 24.0297, "base": 21.0, "spread": 2.0,
        # іноді видає викид, щоб було що позначати як аномалію
        "outlier": (60.0, 0.01),
    },
    {
        "sensor_id": "hum-001", "sensor_type": "humidity", "unit": "%",
        "interval_ms": int(os.getenv("HUMIDITY_INTERVAL_MS", "70")),
        "lat": 49.8415, "lon": 24.0316, "base": 55.0, "spread": 5.0,
        "outlier": (130.0, 0.01),
    },
    {
        "sensor_id": "light-001", "sensor_type": "light", "unit": "lx",
        "interval_ms": int(os.getenv("LIGHT_INTERVAL_MS", "100")),
        "lat": 49.8380, "lon": 24.0280, "base": 400.0, "spread": 80.0,
        "outlier": (-50.0, 0.01),
    },
]

stop_event = threading.Event()
lock = threading.Lock()
stats = {s["sensor_id"]: {"sent": 0, "errors": 0} for s in SENSORS}


def check_config():
    for s in SENSORS:
        if not 20 <= s["interval_ms"] <= 100:
            sys.exit(f"{s['sensor_id']}: інтервал {s['interval_ms']} мс поза діапазоном 20..100")


def make_message(s):
    value = random.gauss(s["base"], s["spread"])
    if random.random() < s["outlier"][1]:
        value = s["outlier"][0]
    return {
        "sensor_id": s["sensor_id"],
        "sensor_type": s["sensor_type"],
        "value": round(value, 2),
        "unit": s["unit"],
        "location": {"lat": s["lat"], "lon": s["lon"]},
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    }


def run_sensor(s):
    session = requests.Session()
    headers = {"x-api-key": API_KEY, "Content-Type": "application/json"}
    interval = s["interval_ms"] / 1000.0
    while not stop_event.is_set():
        started = time.monotonic()
        try:
            r = session.post(API_URL, json=make_message(s), headers=headers, timeout=10)
            ok = r.status_code == 202
        except requests.RequestException:
            ok = False
        with lock:
            stats[s["sensor_id"]]["sent" if ok else "errors"] += 1
        # тримаємо задану частоту, враховуючи час запиту
        stop_event.wait(max(0.0, interval - (time.monotonic() - started)))


def log_stats():
    with lock:
        sent = sum(v["sent"] for v in stats.values())
        err = sum(v["errors"] for v in stats.values())
        detail = ", ".join(f"{k}: {v['sent']}/{v['errors']}" for k, v in stats.items())
    print(f"[{datetime.now().strftime('%H:%M:%S')}] надіслано={sent} помилок={err} ({detail})", flush=True)


def main():
    check_config()
    print(f"Старт емулятора -> {API_URL}, тривалість {DURATION:.0f} с", flush=True)
    threads = [threading.Thread(target=run_sensor, args=(s,), daemon=True) for s in SENSORS]
    for t in threads:
        t.start()
    end = time.monotonic() + DURATION
    try:
        while time.monotonic() < end:
            time.sleep(min(5, max(0.1, end - time.monotonic())))
            log_stats()
    except KeyboardInterrupt:
        pass
    stop_event.set()
    for t in threads:
        t.join(timeout=3)
    print("Зупинено. Підсумок:", flush=True)
    log_stats()


if __name__ == "__main__":
    main()
