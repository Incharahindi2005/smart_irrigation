import logging
import random
import threading
import time
from datetime import datetime, timezone
from backend.config import config
from backend.database import db_manager

logger = logging.getLogger("smartgrow.sensor")

class SensorService:
    def __init__(self):
        self.demo_mode = config.DEMO_MODE
        self.is_real_data = False
        self.last_real_data_timestamp = None
        self._lock = threading.Lock()

        # Initial baseline state for gradual simulation
        self._current_values = {
            "deviceId": "sensor-001",
            "soilMoisture": 42.0,
            "temperature": 31.0,
            "humidity": 55.0,
            "rainfall": 0.0,
            "waterLevel": 78.0,
            "rainDetected": False,
            "lightIntensity": 650,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "DEMO MODE"
        }

        # Simulation loop thread
        self._running = True
        self._thread = threading.Thread(target=self._demo_loop, daemon=True)
        self._thread.start()

    def set_demo_mode(self, enabled: bool):
        with self._lock:
            self.demo_mode = enabled
            if not enabled:
                # If demo mode turned off and no real data received yet
                if not self.is_real_data:
                    self._current_values["source"] = "WAITING FOR HARDWARE"
            else:
                self._current_values["source"] = "DEMO MODE"

    def ingest_real_sensor(self, data: dict):
        """
        Validates and processes real IoT sensor data sent from hardware.
        """
        # 1. Validation
        required_fields = ["soilMoisture", "temperature", "humidity"]
        for f in required_fields:
            if f not in data:
                raise ValueError(f"Missing mandatory field '{f}'")

        try:
            device_id = str(data.get("deviceId", "sensor-001")).strip()
            soil_moisture = float(data["soilMoisture"])
            temperature = float(data["temperature"])
            humidity = float(data["humidity"])
            rainfall = float(data.get("rainfall", 0.0))
            water_level = float(data.get("waterLevel", 80.0))
            rain_detected = bool(data.get("rainDetected", rainfall > 0.5))
            light_intensity = int(data.get("lightIntensity", 500))
        except (ValueError, TypeError) as e:
            raise ValueError(f"Invalid sensor data type: {e}")

        # Range bounds validation
        if not (0 <= soil_moisture <= 100):
            raise ValueError("soilMoisture must be between 0 and 100")
        if not (-10 <= temperature <= 60):
            raise ValueError("temperature must be between -10 and 60 °C")
        if not (0 <= humidity <= 100):
            raise ValueError("humidity must be between 0 and 100")
        if not (0 <= rainfall <= 300):
            raise ValueError("rainfall must be between 0 and 300 mm")
        if not (0 <= water_level <= 100):
            raise ValueError("waterLevel must be between 0 and 100 %")
        if not (0 <= light_intensity <= 100000):
            raise ValueError("lightIntensity must be between 0 and 100000 lux")

        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "deviceId": device_id,
            "soilMoisture": round(soil_moisture, 1),
            "temperature": round(temperature, 1),
            "humidity": round(humidity, 1),
            "rainfall": round(rainfall, 1),
            "waterLevel": round(water_level, 1),
            "rainDetected": rain_detected,
            "lightIntensity": light_intensity,
            "timestamp": now_iso,
            "source": "REAL SENSOR DATA"
        }

        with self._lock:
            self._current_values = doc
            self.is_real_data = True
            self.last_real_data_timestamp = time.time()

        # Persist document to MongoDB Atlas
        db_manager.insert_sensor(doc)

        return doc

    def _demo_loop(self):
        """Background thread executing gradual, realistic drifting when in demo mode."""
        while self._running:
            time.sleep(config.SENSOR_UPDATE_INTERVAL_SECONDS)
            with self._lock:
                if not self.demo_mode:
                    continue

                # Check if real data was recently ingested (less than 60 seconds ago)
                if self.is_real_data and self.last_real_data_timestamp:
                    if time.time() - self.last_real_data_timestamp < 60:
                        continue
                    else:
                        # Fall back to demo mode gracefully
                        self.is_real_data = False

                # Realistic gradual drifting (no jumpy random numbers!)
                sm = self._current_values["soilMoisture"]
                temp = self._current_values["temperature"]
                hum = self._current_values["humidity"]
                wl = self._current_values["waterLevel"]
                lux = self._current_values["lightIntensity"]

                # Natural drift step
                sm += random.choice([-0.4, -0.2, 0.0, 0.1, -0.3])
                temp += random.choice([-0.2, -0.1, 0.0, 0.1, 0.2])
                hum += random.choice([-0.5, -0.2, 0.0, 0.3, 0.5])
                wl += random.choice([-0.1, 0.0, -0.2]) # slow evaporation
                lux += random.choice([-15, -5, 0, 10, 20])

                # Constrain to prompt requirements:
                # Soil moisture: 20-85%
                sm = max(20.0, min(85.0, sm))
                # Temperature: 20-40°C
                temp = max(20.0, min(40.0, temp))
                # Humidity: 30-90%
                hum = max(30.0, min(90.0, hum))
                # Water Level: 0-100%
                wl = max(10.0, min(100.0, wl))
                # Light intensity: 100-1000 lux
                lux = max(100, min(1000, lux))

                # Occasional gentle rainfall simulation
                rainfall = 0.0
                rain_detected = False
                if random.random() < 0.05:
                    rainfall = round(random.uniform(0.5, 3.5), 1)
                    rain_detected = True

                self._current_values = {
                    "deviceId": "sensor-001",
                    "soilMoisture": round(sm, 1),
                    "temperature": round(temp, 1),
                    "humidity": round(hum, 1),
                    "rainfall": rainfall,
                    "waterLevel": round(wl, 1),
                    "rainDetected": rain_detected,
                    "lightIntensity": int(lux),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "source": "DEMO MODE"
                }

                # Persist snapshot to MongoDB Atlas
                db_manager.insert_sensor(self._current_values)

    def get_latest(self):
        with self._lock:
            val = dict(self._current_values)

        # Check staleness if in real mode
        if self.is_real_data and self.last_real_data_timestamp:
            elapsed_sec = time.time() - self.last_real_data_timestamp
            if elapsed_sec > 300: # 5 minutes
                val["status"] = "SENSOR OFFLINE"
                val["staleMinutes"] = round(elapsed_sec / 60, 1)
            else:
                val["status"] = "LIVE"
                val["staleMinutes"] = 0
        else:
            val["status"] = "LIVE (DEMO)" if self.demo_mode else "IDLE"
            val["staleMinutes"] = 0

        return val

    def adjust_simulated_values(self, moisture_delta=0.0, water_delta=0.0):
        """Called by irrigation simulation to smoothly reflect watering."""
        with self._lock:
            self._current_values["soilMoisture"] = max(0.0, min(100.0, self._current_values["soilMoisture"] + moisture_delta))
            self._current_values["waterLevel"] = max(0.0, min(100.0, self._current_values["waterLevel"] + water_delta))
            self._current_values["timestamp"] = datetime.now(timezone.utc).isoformat()
            db_manager.insert_sensor(self._current_values)

sensor_service = SensorService()
