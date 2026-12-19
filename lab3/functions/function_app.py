import json
import logging
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone

import azure.functions as func
import psycopg2

import processing

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

API_KEY = os.getenv("INGEST_API_KEY", "")

# ---------------------------------------------------------------- база даних
_local = threading.local()
_schema_ready = False
_schema_lock = threading.Lock()

DDL = """
CREATE TABLE IF NOT EXISTS measurements (
    sensor_id    TEXT             NOT NULL,
    sensor_type  TEXT             NOT NULL,
    value        DOUBLE PRECISION NOT NULL,
    unit         TEXT             NOT NULL,
    lat          DOUBLE PRECISION NOT NULL,
    lon          DOUBLE PRECISION NOT NULL,
    measured_at  TIMESTAMPTZ      NOT NULL,
    delta        DOUBLE PRECISION,
    is_anomaly   BOOLEAN          NOT NULL DEFAULT FALSE,
    notes        TEXT             NOT NULL DEFAULT '',
    processed_at TIMESTAMPTZ      NOT NULL DEFAULT now(),
    PRIMARY KEY (sensor_id, measured_at)
);
CREATE INDEX IF NOT EXISTS idx_meas_sensor_time ON measurements (sensor_id, measured_at DESC);
"""


def _connect():
    return psycopg2.connect(
        host=os.environ["DB_HOST"], dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        sslmode="require", connect_timeout=10,
    )


def ensure_schema(conn):
    """Таблиця створюється один раз на процес; advisory lock захищає від гонки між екземплярами."""
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        with conn, conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(727)")
            cur.execute(DDL)
        _schema_ready = True


def get_conn():
    """Своє з'єднання на кожен потік: безпечно при паралельній обробці повідомлень."""
    conn = getattr(_local, "conn", None)
    if conn is None or conn.closed:
        conn = _connect()
        _local.conn = conn
    ensure_schema(conn)
    return conn


def reset_conn():
    conn = getattr(_local, "conn", None)
    _local.conn = None
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def json_response(payload, status=200):
    return func.HttpResponse(json.dumps(payload, ensure_ascii=False), status_code=status,
                             mimetype="application/json")


# ------------------------------------------------- 1. приймач: HTTP -> черга
@app.route(route="measurements", methods=["POST"])
@app.service_bus_queue_output(arg_name="outmsg", connection="ServiceBusConnection",
                              queue_name="measurements")
def ingest(req: func.HttpRequest, outmsg: func.Out[str]) -> func.HttpResponse:
    if not API_KEY or req.headers.get("x-api-key") != API_KEY:
        return json_response({"error": "unauthorized"}, 401)
    try:
        body = req.get_json()
    except ValueError:
        return json_response({"error": "validation", "details": ["тіло не є коректним JSON"]}, 400)

    errors, msg = processing.validate(body)
    if errors:
        return json_response({"error": "validation", "details": errors}, 400)

    message_id = str(uuid.uuid4())
    msg["message_id"] = message_id
    outmsg.set(json.dumps(msg))          # лише кладемо в чергу, без обробки
    return json_response({"message_id": message_id}, 202)


# ----------------------------------- 2. обробник: тригер від черги -> база
@app.service_bus_queue_trigger(arg_name="sbmsg", queue_name="measurements",
                               connection="ServiceBusConnection")
def process_measurement(sbmsg: func.ServiceBusMessage):
    # Некоректне повідомлення -> виняток -> після 3 спроб піде в dead-letter чергу
    msg = json.loads(sbmsg.get_body().decode("utf-8"))
    errors, clean = processing.validate(msg)
    if errors:
        raise ValueError(f"невалідне повідомлення: {errors}")

    try:
        conn = get_conn()
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT value FROM measurements WHERE sensor_id=%s AND measured_at < %s "
                "ORDER BY measured_at DESC LIMIT 1",
                (clean["sensor_id"], clean["measured_at"]),
            )
            row = cur.fetchone()
            result = processing.process(clean, row[0] if row else None)
            # Ідемпотентність: PK (sensor_id, measured_at) + ON CONFLICT DO NOTHING
            cur.execute(
                "INSERT INTO measurements (sensor_id, sensor_type, value, unit, lat, lon, "
                "measured_at, delta, is_anomaly, notes) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (result["sensor_id"], result["sensor_type"], result["value"], result["unit"],
                 result["lat"], result["lon"], result["measured_at"], result["delta"],
                 result["is_anomaly"], result["notes"]),
            )
            inserted = cur.rowcount
    except psycopg2.Error:
        reset_conn()      # зламане з'єднання не лишаємо в кеші; повідомлення буде повторене
        raise

    logging.info("sensor=%s type=%s value=%s anomaly=%s %s",
                 result["sensor_id"], result["sensor_type"], result["value"],
                 result["is_anomaly"], "saved" if inserted else "duplicate-skipped")


# --------------------------------------- 3. читання історії: HTTP -> база
@app.route(route="sensors/{sensor_id}/history", methods=["GET"])
def history(req: func.HttpRequest) -> func.HttpResponse:
    sensor_id = req.route_params.get("sensor_id")
    try:
        now = datetime.now(timezone.utc)
        t_to = processing.parse_time(req.params["to"]) if req.params.get("to") else now
        t_from = processing.parse_time(req.params["from"]) if req.params.get("from") else t_to - timedelta(hours=1)
        limit = min(max(int(req.params.get("limit", "100")), 1), 1000)
    except (ValueError, TypeError):
        return json_response({"error": "from/to мають бути ISO 8601 з часовим поясом, limit - число"}, 400)

    try:
        conn = get_conn()
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT sensor_id, sensor_type, value, unit, lat, lon, measured_at, delta, "
                "is_anomaly, notes FROM measurements "
                "WHERE sensor_id=%s AND measured_at BETWEEN %s AND %s "
                "ORDER BY measured_at DESC LIMIT %s",
                (sensor_id, t_from, t_to, limit),
            )
            rows = cur.fetchall()
    except psycopg2.Error as e:
        reset_conn()
        logging.exception("history query failed")
        return json_response({"error": "database", "detail": str(e)}, 503)

    return json_response([
        {"sensor_id": r[0], "sensor_type": r[1], "value": r[2], "unit": r[3],
         "location": {"lat": r[4], "lon": r[5]}, "measured_at": r[6].isoformat(),
         "delta": r[7], "is_anomaly": r[8], "notes": r[9]}
        for r in rows
    ])
