import logging
import threading
import time
from datetime import datetime, timezone
from backend.database import db_manager
from backend.fuzzy_engine import fuzzy_engine
from backend.weather_service import weather_service
from backend.sensor_service import sensor_service

logger = logging.getLogger("smartgrow.irrigation")

class IrrigationService:
    def __init__(self, sensor_svc):
        self.sensor_service = sensor_svc
        self._lock = threading.Lock()

        # State tracking per zone
        self.zones_state = {
            "zone-01": {
                "zoneId": "zone-01",
                "name": "Zone 01 – Tomato Field",
                "crop": "Tomato",
                "soilMoisture": 42.0,
                "moistureStatus": "ENOUGH",
                "mode": "automatic",
                "status": "idle", # idle, running, paused, completed
                "irrigationLevel": "MEDIUM",
                "durationMinutes": 8,
                "durationSecondsTotal": 8 * 60,
                "remainingSeconds": 0,
                "startedAt": None,
                "reason": "Optimal growth cycle",
                "manualOverride": False
            },
            "zone-02": {
                "zoneId": "zone-02",
                "name": "Zone 02 – Vegetable Field",
                "crop": "Vegetables",
                "soilMoisture": 52.0,
                "moistureStatus": "ENOUGH",
                "mode": "automatic",
                "status": "idle",
                "irrigationLevel": "LOW",
                "durationMinutes": 4,
                "durationSecondsTotal": 4 * 60,
                "remainingSeconds": 0,
                "startedAt": None,
                "reason": "Adequate moisture level",
                "manualOverride": False
            },
            "zone-03": {
                "zoneId": "zone-03",
                "name": "Zone 03 – Chilli Field",
                "crop": "Chilli",
                "soilMoisture": 34.0,
                "moistureStatus": "DRY",
                "mode": "automatic",
                "status": "idle",
                "irrigationLevel": "HIGH",
                "durationMinutes": 16,
                "durationSecondsTotal": 16 * 60,
                "remainingSeconds": 0,
                "startedAt": None,
                "reason": "Dry root conditions require hydration",
                "manualOverride": False
            }
        }

        # Water stats tracking
        self.water_stats = {
            "usedTodayLiters": 185.0,
            "usedWeekLiters": 1240.0,
            "usedMonthLiters": 4960.0,
            "estimatedSavedLiters": 420.0,
            "eventsCount": 6,
            "avgDurationMinutes": 9.2
        }

        # Background countdown and simulation ticker
        self._running = True
        self._ticker_thread = threading.Thread(target=self._irrigation_ticker, daemon=True)
        self._ticker_thread.start()

    def get_zone(self, zone_id):
        with self._lock:
            return dict(self.zones_state.get(zone_id, {}))

    def get_all_zones(self):
        with self._lock:
            latest_sensor = self.sensor_service.get_latest()
            # Sync base zone moisture with realistic relative offset
            res = []
            for zid, z in self.zones_state.items():
                z_copy = dict(z)
                z_copy["moistureStatus"] = fuzzy_engine.evaluate_moisture_status(z_copy["soilMoisture"])
                z_copy["formattedRemaining"] = self._format_time(z_copy["remainingSeconds"])
                res.append(z_copy)
            return res

    def _format_time(self, seconds):
        if seconds <= 0:
            return "00:00"
        m = seconds // 60
        s = seconds % 60
        return f"{m:02d}:{s:02d}"

    def start_irrigation(self, zone_id, duration_minutes=None, mode="manual", force_override=False):
        """
        Starts irrigation on a zone with safety checks (Water Tank Level & Rain Delay).
        """
        with self._lock:
            if zone_id not in self.zones_state:
                raise ValueError(f"Unknown zone '{zone_id}'")

            zone = self.zones_state[zone_id]
            latest_sensor = self.sensor_service.get_latest()
            water_level = latest_sensor.get("waterLevel", 80.0)

            # Safety Rule: Water tank level below 20%
            if water_level < 20.0 and not force_override:
                alert_msg = f"Water tank level critical ({water_level:.1f}%). Irrigation blocked to protect pump."
                db_manager.insert_alert({
                    "type": "LOW WATER",
                    "severity": "CRITICAL",
                    "message": alert_msg,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "resolved": False
                })
                raise ValueError(f"SAFETY INTERLOCK: Water tank level is {water_level:.1f}% (below 20%). Automatic irrigation blocked!")

            # Evaluate fuzzy decision if duration not explicitly provided
            weather = weather_service.fetch_weather()
            fuzzy_res = fuzzy_engine.compute(
                soil_moisture=zone["soilMoisture"],
                temperature=latest_sensor.get("temperature", 30),
                humidity=latest_sensor.get("humidity", 50),
                rain_probability=weather.get("rainProbability", 10),
                expected_rainfall=weather.get("expectedRainfall", 0)
            )

            # Rain Delay Safety Check in automatic mode
            if fuzzy_res.get("rainDelay") and mode == "automatic" and not force_override:
                alert_msg = f"Automatic irrigation delayed for {zone['name']}: Heavy rain expected ({fuzzy_res['reason']})."
                db_manager.insert_alert({
                    "type": "HEAVY RAIN EXPECTED",
                    "severity": "INFO",
                    "message": alert_msg,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "resolved": False
                })
                raise ValueError(f"Irrigation delayed: {fuzzy_res['reason']}")

            if duration_minutes is None:
                duration_minutes = fuzzy_res["durationMinutes"] or 8
            duration_minutes = max(1, int(duration_minutes))

            now_iso = datetime.now(timezone.utc).isoformat()
            zone["status"] = "running"
            zone["mode"] = mode
            zone["irrigationLevel"] = fuzzy_res["irrigationLevel"]
            zone["durationMinutes"] = duration_minutes
            zone["durationSecondsTotal"] = duration_minutes * 60
            zone["remainingSeconds"] = duration_minutes * 60
            zone["startedAt"] = now_iso
            zone["reason"] = fuzzy_res["reason"] if mode == "automatic" else "Manual operator command"

            # Record event in MongoDB Atlas
            event_doc = {
                "zoneId": zone_id,
                "zoneName": zone["name"],
                "status": "running",
                "mode": mode,
                "irrigationLevel": zone["irrigationLevel"],
                "durationMinutes": duration_minutes,
                "startedAt": now_iso,
                "stoppedAt": None,
                "reason": zone["reason"]
            }
            db_manager.insert_irrigation_event(event_doc)
            db_manager.update_zone(zone_id, {
                "status": "running",
                "mode": mode,
                "currentDurationRemaining": duration_minutes * 60
            })

            # Update water stats
            self.water_stats["eventsCount"] += 1

            return zone

    def stop_irrigation(self, zone_id):
        with self._lock:
            if zone_id not in self.zones_state:
                raise ValueError(f"Unknown zone '{zone_id}'")

            zone = self.zones_state[zone_id]
            now_iso = datetime.now(timezone.utc).isoformat()
            zone["status"] = "idle"
            zone["remainingSeconds"] = 0
            zone["stoppedAt"] = now_iso

            # Update MongoDB Atlas
            db_manager.update_irrigation_event(zone_id, {
                "status": "stopped",
                "stoppedAt": now_iso
            })
            db_manager.update_zone(zone_id, {
                "status": "idle",
                "currentDurationRemaining": 0
            })

            return zone

    def pause_irrigation(self, zone_id):
        with self._lock:
            if zone_id not in self.zones_state:
                raise ValueError(f"Unknown zone '{zone_id}'")

            zone = self.zones_state[zone_id]
            if zone["status"] == "running":
                zone["status"] = "paused"
                db_manager.update_irrigation_event(zone_id, {"status": "paused"})
            elif zone["status"] == "paused":
                zone["status"] = "running"
                db_manager.update_irrigation_event(zone_id, {"status": "running"})

            return zone

    def set_zone_mode(self, zone_id, mode):
        with self._lock:
            if zone_id not in self.zones_state:
                raise ValueError(f"Unknown zone '{zone_id}'")
            if mode not in ("automatic", "manual"):
                raise ValueError("Mode must be 'automatic' or 'manual'")
            self.zones_state[zone_id]["mode"] = mode
            db_manager.update_zone(zone_id, {"mode": mode})
            return self.zones_state[zone_id]

    def _irrigation_ticker(self):
        """1-second ticker for running zones, moisture increases, tank level drops."""
        while self._running:
            time.sleep(1)
            with self._lock:
                for zid, zone in self.zones_state.items():
                    if zone["status"] == "running":
                        if zone["remainingSeconds"] > 0:
                            zone["remainingSeconds"] -= 1

                            # Every 5 seconds of active watering:
                            if zone["remainingSeconds"] % 5 == 0:
                                # Increase zone soil moisture gradually
                                zone["soilMoisture"] = min(95.0, round(zone["soilMoisture"] + 0.5, 1))
                                zone["moistureStatus"] = fuzzy_engine.evaluate_moisture_status(zone["soilMoisture"])

                                # Decrease water tank level slightly
                                self.sensor_service.adjust_simulated_values(moisture_delta=0.4, water_delta=-0.3)
                                self.water_stats["usedTodayLiters"] += 1.2
                                self.water_stats["usedWeekLiters"] += 1.2

                        else:
                            # Completed!
                            now_iso = datetime.now(timezone.utc).isoformat()
                            zone["status"] = "completed"
                            zone["stoppedAt"] = now_iso
                            db_manager.update_irrigation_event(zid, {
                                "status": "completed",
                                "stoppedAt": now_iso
                            })
                            db_manager.update_zone(zid, {
                                "status": "completed",
                                "currentDurationRemaining": 0,
                                "soilMoisture": zone["soilMoisture"]
                            })
                            # Return to idle shortly
                            zone["status"] = "idle"

    def get_analytics(self):
        """Aggregates sensor, weather, and irrigation stats for graphs."""
        history_sensors = db_manager.get_sensors_history(limit=24)
        fuzzy_history = db_manager.get_fuzzy_history(limit=15)
        irrigation_history = db_manager.get_irrigation_history(limit=15)

        return {
            "waterStats": {
                "usedToday": f"{self.water_stats['usedTodayLiters']:.1f} L",
                "usedWeek": f"{self.water_stats['usedWeekLiters']:.1f} L",
                "usedMonth": f"{self.water_stats['usedMonthLiters']:.1f} L",
                "savedEstimate": f"{self.water_stats['estimatedSavedLiters']:.1f} L",
                "isEstimate": True, # Section 32: Clearly mark ESTIMATED
                "eventsCount": self.water_stats["eventsCount"],
                "avgDuration": f"{self.water_stats['avgDurationMinutes']} min"
            },
            "sensorHistory": list(reversed(history_sensors)),
            "fuzzyHistory": list(reversed(fuzzy_history)),
            "irrigationHistory": irrigation_history
        }

irrigation_service = IrrigationService(sensor_service)
