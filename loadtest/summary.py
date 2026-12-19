"""Короткий підсумок з csv Locust: кількість запитів, частка помилок, p50, p95, p99."""
import csv
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

for r in rows:
    name = r["Name"] if r["Name"] != "Aggregated" else "УСЬОГО"
    total = int(r["Request Count"])
    fails = int(r["Failure Count"])
    pct = 100.0 * fails / total if total else 0.0
    print(f"{name:40} запитів={total:7} помилок={pct:5.2f}% "
          f"p50={r['50%']}мс p95={r['95%']}мс p99={r['99%']}мс "
          f"rps={float(r['Requests/s']):.1f}")
