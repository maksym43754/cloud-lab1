#!/usr/bin/env bash
# Використання:  HOST=http://<адреса> USERS=150 ./loadtest/run.sh <назва_прогону>
# Приклад:       HOST=$(terraform output -raw app_url) USERS=150 ./loadtest/run.sh nocache
set -euo pipefail
: "${HOST:?задай HOST, наприклад HOST=http://labapp-xxxxx.switzerlandnorth.cloudapp.azure.com}"
NAME="${1:?вкажи назву прогону, наприклад nocache}"
cd "$(dirname "$0")"
mkdir -p results
echo "Старт $(date -u +%H:%M:%S) UTC" | tee "results/${NAME}_time.txt"
~/.local/bin/locust -f locustfile.py --headless --host "$HOST" \
  --csv "results/${NAME}" --html "results/${NAME}.html" --only-summary 2>&1 | tee "results/${NAME}_console.txt"
echo "Кінець $(date -u +%H:%M:%S) UTC" | tee -a "results/${NAME}_time.txt"
python3 summary.py "results/${NAME}_stats.csv"
