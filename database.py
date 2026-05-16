"""
database.py — Configuración y conexión a SQLite
Base de datos: airquality.db (se crea automáticamente en la misma carpeta)
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.abspath(os.path.dirname(__file__)), "airquality.db")


def get_db_connection():
    """
    Retorna una conexión a SQLite.
    row_factory permite acceder a las columnas por nombre: row["campo"]
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    Crea las tablas si no existen.
    Se llama una sola vez al arrancar la app.
    """
    conn = get_db_connection()
    try:
        conn.executescript("""
            -- ── Estaciones de monitoreo ────────────────────────────────────
            CREATE TABLE IF NOT EXISTS stations (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                station_id   TEXT    NOT NULL UNIQUE,
                name         TEXT    NOT NULL,
                city         TEXT    NOT NULL,
                latitude     REAL,
                longitude    REAL,
                registered_at TEXT   NOT NULL
            );

            -- ── Lecturas de calidad del aire ───────────────────────────────
            CREATE TABLE IF NOT EXISTS readings (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                station_id    TEXT    NOT NULL,
                timestamp     TEXT    NOT NULL,
                pm25          REAL,        -- Partículas finas µg/m³
                pm10          REAL,        -- Partículas gruesas µg/m³
                co2_ppm       REAL,        -- Dióxido de carbono ppm
                co_ppm        REAL,        -- Monóxido de carbono ppm
                no2_ppb       REAL,        -- Dióxido de nitrógeno ppb
                o3_ppb        REAL,        -- Ozono ppb
                so2_ppb       REAL,        -- Dióxido de azufre ppb
                temperature_c REAL,        -- Temperatura ambiental °C
                humidity_pct  REAL,        -- Humedad relativa %
                aqi           INTEGER,     -- Índice de Calidad del Aire calculado
                aqi_category  TEXT,        -- "Bueno","Moderado","Dañino","Peligroso"
                FOREIGN KEY (station_id) REFERENCES stations(station_id)
            );

            -- ── Alertas generadas ──────────────────────────────────────────
            CREATE TABLE IF NOT EXISTS alerts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                station_id   TEXT NOT NULL,
                alert_type   TEXT NOT NULL,   -- "PM25_HIGH","CO_HIGH","AQI_CRITICAL",...
                message      TEXT NOT NULL,
                value        REAL,
                threshold    REAL,
                triggered_at TEXT NOT NULL,
                FOREIGN KEY (station_id) REFERENCES stations(station_id)
            );

            -- ── Índices ────────────────────────────────────────────────────
            CREATE INDEX IF NOT EXISTS idx_readings_station
                ON readings(station_id);

            CREATE INDEX IF NOT EXISTS idx_readings_timestamp
                ON readings(timestamp);

            CREATE INDEX IF NOT EXISTS idx_alerts_station
                ON alerts(station_id);
        """)
        conn.commit()
    finally:
        conn.close()
