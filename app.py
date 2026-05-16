"""
app.py — API REST para Monitoreo de Calidad del Aire Urbano
Recibe, valida y almacena lecturas de contaminantes atmosféricos.
Stack: Flask + SQLite
"""

from flask import Flask, request, jsonify
from database import init_db, get_db_connection
from validators import validate_station, validate_reading, calculate_aqi, check_alerts
from datetime import datetime
import sqlite3
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

with app.app_context():
    init_db()
    logger.info("Base de datos airquality.db inicializada")


# ── Helpers ───────────────────────────────────────────────────────────────────

def success_response(data, status=200):
    return jsonify({"status": "success", "data": data}), status

def error_response(message, status=400, details=None):
    body = {"status": "error", "message": message}
    if details:
        body["details"] = details
    return jsonify(body), status


# ── Index / Health ─────────────────────────────────────────────────────────────

@app.route("/", methods=["GET"])
def index():
    return jsonify({
        "api":     "Monitoreo de Calidad del Aire Urbano",
        "version": "1.0.0",
        "status":  "online",
        "endpoints": {
            "POST /stations":            "Registrar estación de monitoreo",
            "GET  /stations":            "Listar estaciones",
            "GET  /stations/<id>":       "Detalle de una estación",
            "DELETE /stations/<id>":     "Eliminar estación",
            "POST /readings":            "Enviar lectura de contaminantes",
            "GET  /readings":            "Listar lecturas (filtros: station_id, city, limit)",
            "GET  /readings/<id>":       "Obtener lectura específica",
            "GET  /readings/stats":      "Estadísticas por estación o ciudad",
            "GET  /alerts":              "Consultar alertas generadas",
        }
    })


# ── Estaciones ─────────────────────────────────────────────────────────────────

@app.route("/stations", methods=["POST"])
def register_station():
    """
    Registra una nueva estación de monitoreo.

    {
        "station_id": "EST-BOG-001",     (str, requerido)
        "name":       "Kennedy Norte",   (str, requerido)
        "city":       "Bogotá",          (str, requerido)
        "latitude":   4.6097,            (float, opcional)
        "longitude":  -74.0817           (float, opcional)
    }
    """
    data = request.get_json(silent=True)
    if data is None:
        return error_response("El cuerpo debe ser JSON válido")

    errors = validate_station(data)
    if errors:
        return error_response("Datos de estación inválidos", 422, errors)

    conn = get_db_connection()
    try:
        conn.execute(
            """INSERT INTO stations (station_id, name, city, latitude, longitude, registered_at)
               VALUES (?,?,?,?,?,?)""",
            (
                data["station_id"], data["name"], data["city"],
                data.get("latitude"), data.get("longitude"),
                datetime.utcnow().isoformat()
            )
        )
        conn.commit()
        logger.info(f"Estación registrada: {data['station_id']} — {data['city']}")
        return success_response({"station_id": data["station_id"], "city": data["city"]}, 201)
    except sqlite3.IntegrityError:
        return error_response(f"La estación '{data['station_id']}' ya existe", 409)
    finally:
        conn.close()


@app.route("/stations", methods=["GET"])
def list_stations():
    """Lista todas las estaciones. Filtro opcional: ?city=Bogotá"""
    city = request.args.get("city")
    conn = get_db_connection()
    try:
        if city:
            rows = conn.execute(
                "SELECT * FROM stations WHERE city=? ORDER BY name", (city,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM stations ORDER BY city, name").fetchall()
        return success_response([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/stations/<station_id>", methods=["GET"])
def get_station(station_id):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT * FROM stations WHERE station_id=?", (station_id,)
        ).fetchone()
        if row is None:
            return error_response(f"Estación '{station_id}' no encontrada", 404)
        return success_response(dict(row))
    finally:
        conn.close()


@app.route("/stations/<station_id>", methods=["DELETE"])
def delete_station(station_id):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT id FROM stations WHERE station_id=?", (station_id,)
        ).fetchone()
        if row is None:
            return error_response(f"Estación '{station_id}' no encontrada", 404)
        conn.execute("DELETE FROM readings WHERE station_id=?", (station_id,))
        conn.execute("DELETE FROM alerts   WHERE station_id=?", (station_id,))
        conn.execute("DELETE FROM stations WHERE station_id=?", (station_id,))
        conn.commit()
        logger.info(f"Estación eliminada: {station_id}")
        return success_response({"deleted": station_id})
    finally:
        conn.close()


# ── Lecturas ───────────────────────────────────────────────────────────────────

@app.route("/readings", methods=["POST"])
def receive_reading():
    """
    Recibe una lectura de calidad del aire.

    {
        "station_id":    "EST-BOG-001",  (str, requerido)
        "timestamp":     "2024-06-01T08:00:00",  (ISO 8601, opcional)
        "pm25":          12.4,           (float, µg/m³, 0..999)
        "pm10":          28.1,           (float, µg/m³, 0..999)
        "co2_ppm":       420.0,          (float, ppm, 300..10000)
        "co_ppm":        0.8,            (float, ppm, 0..500)
        "no2_ppb":       18.5,           (float, ppb, 0..2000)
        "o3_ppb":        31.0,           (float, ppb, 0..1000)
        "so2_ppb":       5.2,            (float, ppb, 0..2000)
        "temperature_c": 18.0,           (float, °C, -50..80)
        "humidity_pct":  72.0            (float, %, 0..100)
    }
    """
    data = request.get_json(silent=True)
    if data is None:
        return error_response("El cuerpo debe ser JSON válido")

    errors = validate_reading(data)
    if errors:
        return error_response("Datos de lectura inválidos", 422, errors)

    # Verificar que la estación existe
    conn = get_db_connection()
    station = conn.execute(
        "SELECT station_id FROM stations WHERE station_id=?", (data["station_id"],)
    ).fetchone()
    if station is None:
        conn.close()
        return error_response(
            f"Estación '{data['station_id']}' no registrada. "
            "Registra la estación primero en POST /stations", 404
        )

    # Calcular AQI automáticamente si no viene en el payload
    aqi_val  = data.get("aqi")
    aqi_cat  = data.get("aqi_category")
    if aqi_val is None:
        aqi_val, aqi_cat = calculate_aqi(
            pm25=data.get("pm25"),
            pm10=data.get("pm10")
        )

    ts = data.get("timestamp") or datetime.utcnow().isoformat()

    try:
        cursor = conn.execute(
            """INSERT INTO readings
               (station_id, timestamp, pm25, pm10, co2_ppm, co_ppm,
                no2_ppb, o3_ppb, so2_ppb, temperature_c, humidity_pct, aqi, aqi_category)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data["station_id"], ts,
                data.get("pm25"),   data.get("pm10"),
                data.get("co2_ppm"), data.get("co_ppm"),
                data.get("no2_ppb"), data.get("o3_ppb"), data.get("so2_ppb"),
                data.get("temperature_c"), data.get("humidity_pct"),
                aqi_val, aqi_cat
            )
        )
        conn.commit()
        reading_id = cursor.lastrowid
        logger.info(f"Lectura recibida id={reading_id} estación={data['station_id']} AQI={aqi_val}")

        # Generar alertas automáticas
        data_with_aqi = {**data, "aqi": aqi_val}
        alerts_triggered = check_alerts(data_with_aqi)
        for alert in alerts_triggered:
            conn.execute(
                """INSERT INTO alerts (station_id, alert_type, message, value, threshold, triggered_at)
                   VALUES (?,?,?,?,?,?)""",
                (data["station_id"], alert["alert_type"], alert["message"],
                 alert["value"], alert["threshold"], ts)
            )
            logger.warning(f"ALERTA {alert['alert_type']} en {data['station_id']}: {alert['value']}")
        if alerts_triggered:
            conn.commit()

        return success_response({
            "id":           reading_id,
            "station_id":   data["station_id"],
            "timestamp":    ts,
            "aqi":          aqi_val,
            "aqi_category": aqi_cat,
            "alerts_generated": len(alerts_triggered),
        }, 201)

    except sqlite3.Error as e:
        logger.error(f"Error BD: {e}")
        return error_response("Error interno de base de datos", 500)
    finally:
        conn.close()


@app.route("/readings", methods=["GET"])
def list_readings():
    """
    Lista lecturas con filtros opcionales.
    Query params: station_id, city, limit (máx 500), offset, since (ISO 8601)
    """
    station_id = request.args.get("station_id")
    city       = request.args.get("city")
    limit      = min(int(request.args.get("limit",  50)), 500)
    offset     = int(request.args.get("offset", 0))
    since      = request.args.get("since")

    query  = """
        SELECT r.* FROM readings r
        JOIN stations s ON r.station_id = s.station_id
        WHERE 1=1
    """
    params = []

    if station_id:
        query += " AND r.station_id = ?"
        params.append(station_id)
    if city:
        query += " AND s.city = ?"
        params.append(city)
    if since:
        query += " AND r.timestamp >= ?"
        params.append(since)

    query += " ORDER BY r.timestamp DESC LIMIT ? OFFSET ?"
    params += [limit, offset]

    conn = get_db_connection()
    try:
        rows  = conn.execute(query, params).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
        return success_response({
            "readings": [dict(r) for r in rows],
            "total": total, "limit": limit, "offset": offset
        })
    finally:
        conn.close()


@app.route("/readings/stats", methods=["GET"])
def readings_stats():
    """
    Estadísticas agregadas de contaminantes.
    Query params: station_id, city
    """
    station_id = request.args.get("station_id")
    city       = request.args.get("city")

    join   = "JOIN stations s ON r.station_id = s.station_id" if city else ""
    where  = "WHERE 1=1"
    params = []

    if station_id:
        where += " AND r.station_id=?"
        params.append(station_id)
    if city:
        where += " AND s.city=?"
        params.append(city)

    conn = get_db_connection()
    try:
        row = conn.execute(f"""
            SELECT
                COUNT(*)            AS total_readings,
                ROUND(AVG(pm25),2)  AS avg_pm25,
                ROUND(MAX(pm25),2)  AS max_pm25,
                ROUND(AVG(pm10),2)  AS avg_pm10,
                ROUND(MAX(pm10),2)  AS max_pm10,
                ROUND(AVG(co_ppm),2)  AS avg_co,
                ROUND(AVG(no2_ppb),2) AS avg_no2,
                ROUND(AVG(o3_ppb),2)  AS avg_o3,
                ROUND(AVG(aqi),0)     AS avg_aqi,
                MAX(aqi)              AS max_aqi,
                MIN(timestamp)        AS first_reading,
                MAX(timestamp)        AS last_reading
            FROM readings r {join} {where}
        """, params).fetchone()

        stations_q = conn.execute(
            "SELECT DISTINCT station_id FROM readings"
        ).fetchall()

        return success_response({
            "stats":    dict(row),
            "stations": [s["station_id"] for s in stations_q],
        })
    finally:
        conn.close()


@app.route("/readings/<int:reading_id>", methods=["GET"])
def get_reading(reading_id):
    conn = get_db_connection()
    try:
        row = conn.execute(
            "SELECT * FROM readings WHERE id=?", (reading_id,)
        ).fetchone()
        if row is None:
            return error_response(f"Lectura {reading_id} no encontrada", 404)
        return success_response(dict(row))
    finally:
        conn.close()


# ── Alertas ────────────────────────────────────────────────────────────────────

@app.route("/alerts", methods=["GET"])
def list_alerts():
    """
    Lista alertas generadas.
    Query params: station_id, alert_type, limit
    """
    station_id = request.args.get("station_id")
    alert_type = request.args.get("alert_type")
    limit      = min(int(request.args.get("limit", 50)), 200)

    query  = "SELECT * FROM alerts WHERE 1=1"
    params = []

    if station_id:
        query += " AND station_id=?"
        params.append(station_id)
    if alert_type:
        query += " AND alert_type=?"
        params.append(alert_type)

    query += " ORDER BY triggered_at DESC LIMIT ?"
    params.append(limit)

    conn = get_db_connection()
    try:
        rows = conn.execute(query, params).fetchall()
        return success_response({"alerts": [dict(r) for r in rows], "total": len(rows)})
    finally:
        conn.close()


# ── Error handlers ─────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    return error_response("Ruta no encontrada", 404)

@app.errorhandler(405)
def method_not_allowed(e):
    return error_response("Método no permitido", 405)

@app.errorhandler(500)
def internal_error(e):
    return error_response("Error interno del servidor", 500)


if __name__ == "__main__":
    print("API Calidad del Aire corriendo en http://localhost:5000")
    app.run(debug=True, host="0.0.0.0", port=5000)
