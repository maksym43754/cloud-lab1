"""Чиста логіка (без Azure-залежностей): валідація і обробка вимірювань."""
from datetime import datetime, timezone

SENSOR_TYPES = ("temperature", "humidity", "light")

# допустимі діапазони у стандартних одиницях (C, %, lx)
RANGES = {
    "temperature": (-50.0, 60.0),
    "humidity": (0.0, 100.0),
    "light": (0.0, 100000.0),
}
# максимальний "нормальний" стрибок між двома сусідніми вимірюваннями
MAX_DELTA = {"temperature": 8.0, "humidity": 25.0, "light": 5000.0}


def parse_time(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("час без часового поясу")
    return dt.astimezone(timezone.utc)


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate(body):
    """Повертає (список помилок, нормалізоване повідомлення | None)."""
    errors = []
    if not isinstance(body, dict):
        return ["тіло запиту має бути JSON-об'єктом"], None

    sensor_id = body.get("sensor_id")
    if not isinstance(sensor_id, str) or not sensor_id.strip():
        errors.append("sensor_id: обов'язковий непорожній рядок")

    sensor_type = body.get("sensor_type")
    if sensor_type not in SENSOR_TYPES:
        errors.append(f"sensor_type: один із {list(SENSOR_TYPES)}")

    if not _is_number(body.get("value")):
        errors.append("value: обов'язкове число")

    unit = body.get("unit")
    if not isinstance(unit, str) or not unit.strip():
        errors.append("unit: обов'язковий непорожній рядок")

    loc = body.get("location")
    lat = lon = None
    if not isinstance(loc, dict) or not _is_number(loc.get("lat")) or not _is_number(loc.get("lon")):
        errors.append("location: об'єкт з числовими lat і lon")
    else:
        lat, lon = float(loc["lat"]), float(loc["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            errors.append("location: lat у [-90;90], lon у [-180;180]")

    measured_at = None
    try:
        measured_at = parse_time(body.get("measured_at"))
    except (ValueError, TypeError):
        errors.append("measured_at: час ISO 8601 з часовим поясом (UTC)")

    if errors:
        return errors, None
    return [], {
        "sensor_id": sensor_id.strip(),
        "sensor_type": sensor_type,
        "value": float(body["value"]),
        "unit": unit.strip(),
        "lat": lat,
        "lon": lon,
        "location": {"lat": lat, "lon": lon},
        "measured_at": measured_at.isoformat(),
    }


def process(msg, previous_value):
    """Змістовна обробка за типом датчика. Повертає dict для запису в базу."""
    t = msg["sensor_type"]
    value, unit = msg["value"], msg["unit"]
    notes = []

    if t == "temperature":
        # перерахунок одиниць: усе зберігаємо в градусах Цельсія
        if unit.upper() in ("F", "°F"):
            value, unit = round((value - 32) * 5 / 9, 2), "C"
            notes.append("converted_F_to_C")
    elif t == "humidity":
        unit = "%"
    elif t == "light":
        unit = "lx"

    lo, hi = RANGES[t]
    anomaly = not (lo <= value <= hi)
    if anomaly:
        notes.append("out_of_range")

    delta = None
    if previous_value is not None:
        delta = round(value - previous_value, 3)
        if abs(delta) > MAX_DELTA[t] and not anomaly:
            anomaly = True
            notes.append("sudden_change")

    return {
        **msg,
        "value": round(value, 3),
        "unit": unit,
        "delta": delta,
        "is_anomaly": anomaly,
        "notes": ",".join(notes),
    }
