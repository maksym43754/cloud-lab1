"""Профіль "мало записів, багато читань".

Один віртуальний користувач у циклі:
  1 запис (POST /notes) і 9 читань:
    4 рази список нотаток, 3 рази нотатка за id (перша з них щойно створена),
    2 рази дані автора.

Три фази (разом 10 хвилин):
  наростання від 0 до USERS за 180 с, стале навантаження 300 с, спад до 0 за 120 с.

Параметри через змінні середовища: USERS (за замовчуванням 150), WAIT_MIN і WAIT_MAX (с між діями).
"""
import math
import os
import random

from locust import HttpUser, LoadTestShape, between, task

USERS = int(os.getenv("USERS", "150"))
WAIT_MIN = float(os.getenv("WAIT_MIN", "0.05"))
WAIT_MAX = float(os.getenv("WAIT_MAX", "0.15"))

RAMP_UP, HOLD, RAMP_DOWN = 180, 300, 120


class Reader(HttpUser):
    wait_time = between(WAIT_MIN, WAIT_MAX)

    @task
    def session(self):
        author = f"user{random.randint(1, 200)}"
        with self.client.post("/notes", json={"text": f"note {random.random()}", "author": author},
                              name="POST /notes", catch_response=True) as r:
            if r.status_code != 201:
                r.failure(f"status {r.status_code}")
                return
            note_id = r.json()["id"]

        for _ in range(4):
            self.client.get("/notes?limit=20", name="GET /notes?limit=20")
        self.client.get(f"/notes/{note_id}", name="GET /notes/[id] (щойно створена)")
        for _ in range(2):
            other = max(1, note_id - random.randint(1, 50))
            with self.client.get(f"/notes/{other}", name="GET /notes/[id]", catch_response=True) as r:
                if r.status_code in (200, 404):
                    r.success()
        for _ in range(2):
            self.client.get(f"/authors/{author}", name="GET /authors/[name]")


class ThreePhases(LoadTestShape):
    def tick(self):
        t = self.get_run_time()
        total = RAMP_UP + HOLD + RAMP_DOWN
        if t < RAMP_UP:
            return max(1, math.ceil(USERS * t / RAMP_UP)), USERS / RAMP_UP
        if t < RAMP_UP + HOLD:
            return USERS, USERS / RAMP_UP
        if t < total:
            return max(1, math.ceil(USERS * (total - t) / RAMP_DOWN)), USERS / RAMP_DOWN
        return None
