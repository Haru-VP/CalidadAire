"""
test_api.py — Pruebas para la API de Calidad del Aire
Ejecutar con la API corriendo: python test_api.py
"""
import requests, json

BASE = "http://localhost:5000"

def show(label, r):
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"  HTTP {r.status_code}")
    print(json.dumps(r.json(), indent=2, ensure_ascii=False))

# 1. Health check
show("GET /", requests.get(f"{BASE}/"))

# 2. Registrar estación
show("POST /stations", requests.post(f"{BASE}/stations", json={
    "station_id": "EST-PST-001",
    "name":       "Estación Centro Pasto",
    "city":       "Pasto",
    "latitude":   1.2136,
    "longitude":  -77.2811
}))

# 3. Registrar segunda estación
show("POST /stations (Cali)", requests.post(f"{BASE}/stations", json={
    "station_id": "EST-CAL-001",
    "name":       "Estación Chipichape",
    "city":       "Cali",
    "latitude":   3.4516,
    "longitude":  -76.5320
}))

# 4. Duplicado → 409
show("POST /stations (duplicado → 409)", requests.post(f"{BASE}/stations", json={
    "station_id": "EST-PST-001", "name": "Otra", "city": "Pasto"
}))

# 5. Lectura válida (AQI moderado)
show("POST /readings (AQI moderado)", requests.post(f"{BASE}/readings", json={
    "station_id":    "EST-PST-001",
    "pm25":          18.0,
    "pm10":          35.0,
    "co2_ppm":       415.0,
    "co_ppm":        0.5,
    "no2_ppb":       22.0,
    "o3_ppb":        40.0,
    "so2_ppb":       4.0,
    "temperature_c": 16.0,
    "humidity_pct":  78.0
}))

# 6. Lectura con contaminación alta → genera alerta
show("POST /readings (PM2.5 alto → alerta)", requests.post(f"{BASE}/readings", json={
    "station_id":    "EST-PST-001",
    "pm25":          75.0,
    "pm10":          120.0,
    "co_ppm":        10.5,
    "temperature_c": 17.5,
    "humidity_pct":  80.0
}))

# 7. Datos inválidos → 422
show("POST /readings (inválido → 422)", requests.post(f"{BASE}/readings", json={
    "station_id": "EST-PST-001",
    "pm25": -5,
    "humidity_pct": 150
}))

# 8. Estación no registrada → 404
show("POST /readings (estación no existe → 404)", requests.post(f"{BASE}/readings", json={
    "station_id": "NO-EXISTE", "pm25": 10.0
}))

# 9. Listar lecturas
show("GET /readings?station_id=EST-PST-001",
     requests.get(f"{BASE}/readings", params={"station_id": "EST-PST-001"}))

# 10. Estadísticas
show("GET /readings/stats?station_id=EST-PST-001",
     requests.get(f"{BASE}/readings/stats", params={"station_id": "EST-PST-001"}))

# 11. Alertas
show("GET /alerts", requests.get(f"{BASE}/alerts"))

print("\n✅ Pruebas completadas")
