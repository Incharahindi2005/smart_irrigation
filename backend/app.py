import os
import logging
from datetime import datetime, timezone
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

from backend.config import config, BASE_DIR
from backend.database import db_manager
from backend.fuzzy_engine import fuzzy_engine
from backend.weather_service import weather_service
from backend.sensor_service import sensor_service
from backend.irrigation_service import irrigation_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("smartgrow.app")

# Initialize Flask app
frontend_dir = BASE_DIR / "frontend"
app = Flask(__name__, static_folder=str(frontend_dir), static_url_path="")
CORS(app)

# ----------------- Frontend Route -----------------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

@app.route("/<path:path>")
def static_files(path):
    file_path = os.path.join(app.static_folder, path)
    if os.path.exists(file_path):
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")

# ----------------- System & Health Endpoints -----------------

@app.route("/api/health", methods=["GET"])
def health():
    db_status = db_manager.get_status()
    weather_stat = weather_service.get_status()
    latest_sensor = sensor_service.get_latest()

    return jsonify({
        "status": "ok",
        "system": "SMARTGROW - Smart Irrigation System",
        "database": "connected" if db_status["connected"] else "disconnected",
        "databaseDetails": db_status,
        "weather": "available" if weather_stat["available"] else "unavailable",
        "weatherDetails": weather_stat,
        "demoMode": sensor_service.demo_mode,
        "sensorSource": latest_sensor.get("source", "DEMO MODE"),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }), 200

@app.route("/api/database/status", methods=["GET"])
def database_status():
    status = db_manager.get_status()
    http_code = 200 if status["connected"] else 200  # Return 200 with honest status JSON
    return jsonify(status), http_code

# ----------------- Sensor Endpoints -----------------

@app.route("/api/sensors", methods=["GET"])
def get_sensors():
    limit = request.args.get("limit", default=30, type=int)
    history = db_manager.get_sensors_history(limit=min(limit, 100))
    return jsonify({
        "count": len(history),
        "data": history
    }), 200

@app.route("/api/sensors", methods=["POST"])
def post_sensor():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid request body. JSON required."}), 400

    try:
        saved_doc = sensor_service.ingest_real_sensor(data)
        logger.info(f"Ingested real IoT sensor reading from device {saved_doc.get('deviceId')}")
        return jsonify({
            "message": "Sensor data received and stored in MongoDB Atlas successfully",
            "data": saved_doc
        }), 201
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        logger.error(f"Error handling sensor POST: {e}")
        return jsonify({"error": "Internal server error saving sensor data"}), 500

@app.route("/api/sensors/latest", methods=["GET"])
def get_latest_sensor():
    latest = sensor_service.get_latest()
    return jsonify(latest), 200

@app.route("/api/demo/toggle", methods=["POST"])
def toggle_demo_mode():
    data = request.get_json() or {}
    enabled = data.get("enabled", not sensor_service.demo_mode)
    sensor_service.set_demo_mode(bool(enabled))
    return jsonify({
        "message": f"Demo Mode set to {sensor_service.demo_mode}",
        "demoMode": sensor_service.demo_mode
    }), 200

# ----------------- Weather Endpoints -----------------

@app.route("/api/weather", methods=["GET"])
def get_weather():
    force = request.args.get("force", default=False, type=bool)
    current = weather_service.fetch_weather(force=force)
    return jsonify(current), 200

@app.route("/api/weather/forecast", methods=["GET"])
def get_forecast():
    forecast = weather_service.get_forecast()
    return jsonify({
        "location": weather_service.location,
        "forecast": forecast
    }), 200

# ----------------- Fuzzy Logic & AI Decision Endpoints -----------------

@app.route("/api/fuzzy/decision", methods=["POST"])
def make_fuzzy_decision():
    data = request.get_json() or {}

    # Read provided inputs, or pull automatically from latest sensors and weather
    latest_sensor = sensor_service.get_latest()
    current_weather = weather_service.fetch_weather()

    soil_moisture = data.get("soilMoisture", latest_sensor.get("soilMoisture", 42.0))
    temperature = data.get("temperature", latest_sensor.get("temperature", 31.0))
    humidity = data.get("humidity", latest_sensor.get("humidity", 55.0))
    rain_probability = data.get("rainProbability", current_weather.get("rainProbability", 10.0))
    expected_rainfall = data.get("expectedRainfall", current_weather.get("expectedRainfall", 0.0))

    decision = fuzzy_engine.compute(
        soil_moisture=float(soil_moisture),
        temperature=float(temperature),
        humidity=float(humidity),
        rain_probability=float(rain_probability),
        expected_rainfall=float(expected_rainfall)
    )

    # Persist fuzzy decision document into MongoDB Atlas
    record_doc = {
        "soilMoisture": decision["inputs"]["soilMoisture"],
        "temperature": decision["inputs"]["temperature"],
        "humidity": decision["inputs"]["humidity"],
        "rainProbability": decision["inputs"]["rainProbability"],
        "expectedRainfall": decision["inputs"]["expectedRainfall"],
        "rainfall": latest_sensor.get("rainfall", 0),
        "irrigationNeed": decision["irrigationLevel"],
        "irrigationScore": decision["score"],
        "moistureStatus": decision["moistureStatus"],
        "durationMinutes": decision["durationMinutes"],
        "priority": decision["priority"],
        "reason": decision["reason"],
        "action": decision["action"],
        "rainDelay": decision["rainDelay"],
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    db_manager.insert_fuzzy_decision(record_doc)

    return jsonify(decision), 200

@app.route("/api/fuzzy/latest", methods=["GET"])
def get_latest_fuzzy_decision():
    latest = db_manager.get_latest_fuzzy_decision()
    if not latest:
        # Generate fresh from current live states
        latest_sensor = sensor_service.get_latest()
        current_weather = weather_service.fetch_weather()
        latest = fuzzy_engine.compute(
            soil_moisture=latest_sensor.get("soilMoisture", 42),
            temperature=latest_sensor.get("temperature", 31),
            humidity=latest_sensor.get("humidity", 55),
            rain_probability=current_weather.get("rainProbability", 10),
            expected_rainfall=current_weather.get("expectedRainfall", 0)
        )
    return jsonify(latest), 200

# ----------------- Irrigation Endpoints -----------------

@app.route("/api/irrigation/status", methods=["GET"])
def get_irrigation_status():
    zones = irrigation_service.get_all_zones()
    latest_sensor = sensor_service.get_latest()
    active_count = sum(1 for z in zones if z["status"] == "running")

    return jsonify({
        "activeCount": active_count,
        "waterTankLevel": latest_sensor.get("waterLevel", 80.0),
        "zones": zones,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }), 200

@app.route("/api/irrigation/start", methods=["POST"])
def start_irrigation():
    data = request.get_json() or {}
    zone_id = data.get("zoneId", "zone-01")
    duration = data.get("durationMinutes")
    mode = data.get("mode", "manual")
    force_override = bool(data.get("forceOverride", False))

    try:
        zone = irrigation_service.start_irrigation(
            zone_id=zone_id,
            duration_minutes=duration,
            mode=mode,
            force_override=force_override
        )
        return jsonify({
            "message": f"Irrigation started on {zone['name']}",
            "zone": zone
        }), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.error(f"Error starting irrigation: {e}")
        return jsonify({"error": "Failed to start irrigation"}), 500

@app.route("/api/irrigation/stop", methods=["POST"])
def stop_irrigation():
    data = request.get_json() or {}
    zone_id = data.get("zoneId", "zone-01")
    try:
        zone = irrigation_service.stop_irrigation(zone_id=zone_id)
        return jsonify({
            "message": f"Irrigation stopped on {zone['name']}",
            "zone": zone
        }), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/irrigation/pause", methods=["POST"])
def pause_irrigation():
    data = request.get_json() or {}
    zone_id = data.get("zoneId", "zone-01")
    try:
        zone = irrigation_service.pause_irrigation(zone_id=zone_id)
        return jsonify({
            "message": f"Irrigation toggled on {zone['name']}",
            "zone": zone
        }), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/irrigation/mode", methods=["POST"])
def set_irrigation_mode():
    data = request.get_json() or {}
    zone_id = data.get("zoneId", "zone-01")
    mode = data.get("mode", "automatic")
    try:
        zone = irrigation_service.set_zone_mode(zone_id, mode)
        return jsonify({
            "message": f"Mode updated to {mode} for {zone['name']}",
            "zone": zone
        }), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

# ----------------- Zones & Farm Endpoints -----------------

@app.route("/api/zones", methods=["GET"])
def get_zones():
    zones = irrigation_service.get_all_zones()
    return jsonify({
        "count": len(zones),
        "zones": zones
    }), 200

# ----------------- Alerts Endpoints -----------------

@app.route("/api/alerts", methods=["GET"])
def get_alerts():
    limit = request.args.get("limit", default=20, type=int)
    alerts = db_manager.get_alerts(limit=limit)
    return jsonify({
        "count": len(alerts),
        "alerts": alerts
    }), 200

@app.route("/api/alerts/resolve", methods=["POST"])
def resolve_alert():
    data = request.get_json() or {}
    alert_type = data.get("type") or data.get("message")
    if not alert_type:
        return jsonify({"error": "Missing alert 'type' or 'message'"}), 400
    db_manager.resolve_alert(alert_type)
    return jsonify({"message": f"Alert '{alert_type}' resolved successfully"}), 200

# ----------------- Analytics Endpoints -----------------

@app.route("/api/analytics", methods=["GET"])
def get_analytics():
    data = irrigation_service.get_analytics()
    return jsonify(data), 200

if __name__ == "__main__":
    logger.info(f"Starting SMARTGROW server on port {config.PORT}...")
    app.run(host="0.0.0.0", port=config.PORT, debug=(config.FLASK_ENV == "development"))
