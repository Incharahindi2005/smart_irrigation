import unittest
import json
from backend.app import app
from backend.fuzzy_engine import fuzzy_engine
from backend.database import db_manager
from backend.sensor_service import sensor_service
from backend.irrigation_service import irrigation_service

class SmartGrowComprehensiveTestSuite(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.client.testing = True

    # ==========================================
    # 1. FUZZY LOGIC TESTS (Section 43 & 44)
    # ==========================================

    def test_fuzzy_test_1_high(self):
        """TEST 1 – HIGH: sm=20, temp=35, hum=35, rp=5, er=0"""
        res = fuzzy_engine.compute(
            soil_moisture=20,
            temperature=35,
            humidity=35,
            rain_probability=5,
            expected_rainfall=0
        )
        self.assertEqual(res["irrigationLevel"], "HIGH")
        self.assertGreaterEqual(res["score"], 68)
        self.assertEqual(res["moistureStatus"], "DRY")
        self.assertGreater(res["durationMinutes"], 12)

    def test_fuzzy_test_2_medium(self):
        """TEST 2 – MEDIUM: sm=45, temp=31, hum=50, rp=10, er=0"""
        res = fuzzy_engine.compute(
            soil_moisture=45,
            temperature=31,
            humidity=50,
            rain_probability=10,
            expected_rainfall=0
        )
        self.assertEqual(res["irrigationLevel"], "MEDIUM")
        self.assertGreaterEqual(res["score"], 38)
        self.assertLessEqual(res["score"], 68)
        self.assertEqual(res["moistureStatus"], "ENOUGH")

    def test_fuzzy_test_3_low(self):
        """TEST 3 – LOW: sm=80, temp=28, hum=70, rp=20, er=0"""
        res = fuzzy_engine.compute(
            soil_moisture=80,
            temperature=28,
            humidity=70,
            rain_probability=20,
            expected_rainfall=0
        )
        self.assertEqual(res["irrigationLevel"], "LOW")
        self.assertLess(res["score"], 38)
        self.assertEqual(res["moistureStatus"], "WET")

    def test_fuzzy_test_4_rain_delay(self):
        """TEST 4 – RAIN DELAY: sm=25, temp=30, hum=60, rp=90, er=15"""
        res = fuzzy_engine.compute(
            soil_moisture=25,
            temperature=30,
            humidity=60,
            rain_probability=90,
            expected_rainfall=15
        )
        self.assertEqual(res["irrigationLevel"], "LOW")
        self.assertEqual(res["action"], "DELAY IRRIGATION")
        self.assertTrue(res["rainDelay"])
        self.assertEqual(res["durationMinutes"], 0)

    def test_fuzzy_test_5_dry_hot(self):
        """TEST 5 – DRY + HOT: sm=15, temp=38, hum=30, rp=5, er=0"""
        res = fuzzy_engine.compute(
            soil_moisture=15,
            temperature=38,
            humidity=30,
            rain_probability=5,
            expected_rainfall=0
        )
        self.assertEqual(res["irrigationLevel"], "HIGH")
        self.assertGreaterEqual(res["score"], 68)
        self.assertEqual(res["moistureStatus"], "DRY")

    def test_moisture_status_classification(self):
        """Section 15: DRY (<35), ENOUGH (35-65), WET (>65)"""
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(25), "DRY")
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(34.9), "DRY")
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(35), "ENOUGH")
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(50), "ENOUGH")
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(65), "ENOUGH")
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(65.1), "WET")
        self.assertEqual(fuzzy_engine.evaluate_moisture_status(85), "WET")

    # ==========================================
    # 2. SENSOR VALIDATION & INGESTION TESTS
    # ==========================================

    def test_sensor_ingestion_valid(self):
        payload = {
            "deviceId": "sensor-test-01",
            "soilMoisture": 42.0,
            "temperature": 31.0,
            "humidity": 55.0,
            "rainfall": 0.0,
            "waterLevel": 78.0,
            "rainDetected": False,
            "lightIntensity": 650
        }
        res = self.client.post("/api/sensors", json=payload)
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertEqual(data["data"]["deviceId"], "sensor-test-01")
        self.assertEqual(data["data"]["source"], "REAL SENSOR DATA")

    def test_sensor_ingestion_invalid_bounds(self):
        payload = {
            "deviceId": "sensor-bad",
            "soilMoisture": 150.0, # invalid > 100%
            "temperature": 31.0,
            "humidity": 55.0
        }
        res = self.client.post("/api/sensors", json=payload)
        self.assertEqual(res.status_code, 400)
        self.assertIn("soilMoisture", res.get_json()["error"])

    def test_sensor_ingestion_missing_required(self):
        payload = {"deviceId": "sensor-incomplete"}
        res = self.client.post("/api/sensors", json=payload)
        self.assertEqual(res.status_code, 400)

    # ==========================================
    # 3. IRRIGATION & WATER SAFETY TESTS
    # ==========================================

    def test_water_tank_safety_lockout(self):
        """Section 18: If water tank level is below 20%, automatic irrigation is blocked."""
        # Force simulated water tank level to critical 15%
        sensor_service._current_values["waterLevel"] = 15.0

        with self.assertRaises(ValueError) as ctx:
            irrigation_service.start_irrigation("zone-01", duration_minutes=10, mode="automatic", force_override=False)
        self.assertIn("below 20%", str(ctx.exception))

        # Restore water tank level
        sensor_service._current_values["waterLevel"] = 80.0

    def test_irrigation_start_stop(self):
        sensor_service._current_values["waterLevel"] = 85.0
        # Start irrigation
        zone = irrigation_service.start_irrigation("zone-01", duration_minutes=5, mode="manual")
        self.assertEqual(zone["status"], "running")
        self.assertEqual(zone["remainingSeconds"], 300)

        # Stop irrigation
        stopped = irrigation_service.stop_irrigation("zone-01")
        self.assertEqual(stopped["status"], "idle")
        self.assertEqual(stopped["remainingSeconds"], 0)

    # ==========================================
    # 4. API & SYSTEM HEALTH TESTS
    # ==========================================

    def test_health_endpoint(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("database", data)
        self.assertIn("weather", data)
        self.assertIn("demoMode", data)

    def test_database_status_endpoint(self):
        res = self.client.get("/api/database/status")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["provider"], "MongoDB Atlas")
        self.assertEqual(data["cloud"], "AWS")
        self.assertIn(data["status"], ["Connected", "Disconnected"])

    def test_weather_endpoints(self):
        res = self.client.get("/api/weather")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("temperature", data)
        self.assertIn("humidity", data)
        self.assertIn("rainProbability", data)

        res_fc = self.client.get("/api/weather/forecast")
        self.assertEqual(res_fc.status_code, 200)
        fc_data = res_fc.get_json()
        self.assertGreaterEqual(len(fc_data["forecast"]), 5)

    def test_fuzzy_api_endpoint(self):
        payload = {
            "soilMoisture": 42,
            "temperature": 31,
            "humidity": 55,
            "rainProbability": 10,
            "expectedRainfall": 0
        }
        res = self.client.post("/api/fuzzy/decision", json=payload)
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn(data["irrigationLevel"], ["LOW", "MEDIUM", "HIGH"])
        self.assertEqual(data["moistureStatus"], "ENOUGH")
        self.assertGreaterEqual(data["score"], 0)
        self.assertLessEqual(data["score"], 100)

if __name__ == "__main__":
    unittest.main()
