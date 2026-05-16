"""
validators.py — Validación de datos de entrada
Sistema de Monitoreo de Calidad del Aire Urbano
"""


def validate_station(data: dict) -> dict:
    """Valida el registro de una estación de monitoreo."""
    errors = {}

    if not data.get("station_id"):
        errors["station_id"] = "Campo requerido"
    elif not isinstance(data["station_id"], str) or len(data["station_id"]) > 64:
        errors["station_id"] = "Debe ser string de máximo 64 caracteres"

    if not data.get("name"):
        errors["name"] = "Campo requerido"
    elif len(data["name"]) > 128:
        errors["name"] = "Máximo 128 caracteres"

    if not data.get("city"):
        errors["city"] = "Campo requerido"
    elif len(data["city"]) > 100:
        errors["city"] = "Máximo 100 caracteres"

    if "latitude" in data and data["latitude"] is not None:
        try:
            lat = float(data["latitude"])
            if not (-90 <= lat <= 90):
                errors["latitude"] = "Debe estar entre -90 y 90"
        except (TypeError, ValueError):
            errors["latitude"] = "Debe ser un número"

    if "longitude" in data and data["longitude"] is not None:
        try:
            lon = float(data["longitude"])
            if not (-180 <= lon <= 180):
                errors["longitude"] = "Debe estar entre -180 y 180"
        except (TypeError, ValueError):
            errors["longitude"] = "Debe ser un número"

    return errors


def validate_reading(data: dict) -> dict:
    """Valida una lectura de calidad del aire."""
    errors = {}

    if not data.get("station_id"):
        errors["station_id"] = "Campo requerido"

    # Rangos físicamente válidos para cada contaminante
    numeric_ranges = {
        "pm25":          (0,    999,   "µg/m³"),
        "pm10":          (0,    999,   "µg/m³"),
        "co2_ppm":       (300,  10000, "ppm"),
        "co_ppm":        (0,    500,   "ppm"),
        "no2_ppb":       (0,    2000,  "ppb"),
        "o3_ppb":        (0,    1000,  "ppb"),
        "so2_ppb":       (0,    2000,  "ppb"),
        "temperature_c": (-50,  80,    "°C"),
        "humidity_pct":  (0,    100,   "%"),
        "aqi":           (0,    500,   ""),
    }

    for field, (min_val, max_val, unit) in numeric_ranges.items():
        if field in data and data[field] is not None:
            try:
                val = float(data[field])
                if not (min_val <= val <= max_val):
                    errors[field] = f"Debe estar entre {min_val} y {max_val} {unit}".strip()
            except (TypeError, ValueError):
                errors[field] = "Debe ser un número"

    if "aqi_category" in data and data["aqi_category"] is not None:
        valid = {"Bueno", "Moderado", "Dañino para grupos sensibles", "Dañino", "Muy dañino", "Peligroso"}
        if data["aqi_category"] not in valid:
            errors["aqi_category"] = f"Debe ser uno de: {', '.join(sorted(valid))}"

    return errors


# ── Cálculo automático de AQI ─────────────────────────────────────────────────

def calculate_aqi(pm25=None, pm10=None) -> tuple:
    """
    Calcula el AQI (Air Quality Index) basado en PM2.5 o PM10.
    Retorna (aqi_value, aqi_category).
    Basado en la escala de la EPA de EE.UU. (ampliamente adoptada).
    """
    if pm25 is None and pm10 is None:
        return None, None

    # Breakpoints EPA para PM2.5
    pm25_breakpoints = [
        (0.0,   12.0,  0,   50,  "Bueno"),
        (12.1,  35.4,  51,  100, "Moderado"),
        (35.5,  55.4,  101, 150, "Dañino para grupos sensibles"),
        (55.5,  150.4, 151, 200, "Dañino"),
        (150.5, 250.4, 201, 300, "Muy dañino"),
        (250.5, 500.0, 301, 500, "Peligroso"),
    ]

    aqi_val = None
    if pm25 is not None:
        for c_lo, c_hi, i_lo, i_hi, _ in pm25_breakpoints:
            if c_lo <= pm25 <= c_hi:
                aqi_val = round(((i_hi - i_lo) / (c_hi - c_lo)) * (pm25 - c_lo) + i_lo)
                break

    if aqi_val is None:
        return None, None

    category = "Bueno"
    for _, _, i_lo, i_hi, cat in pm25_breakpoints:
        if i_lo <= aqi_val <= i_hi:
            category = cat
            break

    return aqi_val, category


# ── Umbrales de alerta ────────────────────────────────────────────────────────

ALERT_THRESHOLDS = {
    "pm25":    {"threshold": 55.5,  "type": "PM25_HIGH",   "msg": "PM2.5 supera nivel dañino"},
    "pm10":    {"threshold": 154.0, "type": "PM10_HIGH",   "msg": "PM10 supera nivel dañino"},
    "co_ppm":  {"threshold": 9.0,   "type": "CO_HIGH",     "msg": "CO supera límite de seguridad"},
    "no2_ppb": {"threshold": 100.0, "type": "NO2_HIGH",    "msg": "NO₂ supera nivel de precaución"},
    "o3_ppb":  {"threshold": 70.0,  "type": "O3_HIGH",     "msg": "Ozono supera nivel de precaución"},
    "aqi":     {"threshold": 150,   "type": "AQI_CRITICAL","msg": "AQI en nivel dañino o superior"},
}


def check_alerts(data: dict) -> list:
    """
    Evalúa si algún valor supera umbrales de alerta.
    Retorna lista de dicts con las alertas generadas.
    """
    triggered = []
    for field, cfg in ALERT_THRESHOLDS.items():
        val = data.get(field)
        if val is not None:
            try:
                if float(val) >= cfg["threshold"]:
                    triggered.append({
                        "alert_type": cfg["type"],
                        "message":    cfg["msg"],
                        "value":      float(val),
                        "threshold":  cfg["threshold"],
                    })
            except (TypeError, ValueError):
                pass
    return triggered
