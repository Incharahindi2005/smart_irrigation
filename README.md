# SMARTGROW – Smart Irrigation System

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0.3-green.svg)](https://flask.palletsprojects.com/)
[![MongoDB](https://img.shields.io/badge/MongoDB%20Atlas-AWS%20Cloud-brightgreen.svg)](https://www.mongodb.com/atlas)
[![scikit-fuzzy](https://img.shields.io/badge/AI-scikit--fuzzy-orange.svg)](https://github.com/scikit-fuzzy/scikit-fuzzy)
[![License](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)

An end-to-end, autonomous agricultural IoT platform combining **IoT Edge Sensors**, **OpenWeatherMap Precipitation Forecasts**, **Mamdani Fuzzy Logic Inference (`scikit-fuzzy`)**, and **MongoDB Atlas (AWS Cloud)** for precise, water-conserving irrigation scheduling.

---

## 1. System Architecture

```text
       IoT Sensor Telemetry (7 Sensors)
                     ↓
             POST /api/sensors
                     ↓
        Python Flask REST API Server
                     ↓
        MongoDB Atlas (AWS Cloud DB)
                     ↓
             Latest Sensor Data
                     +
         OpenWeatherMap Forecast API
                     ↓
           FUZZY LOGIC ENGINE
             (scikit-fuzzy)
                     ↓
      LOW / MEDIUM / HIGH Irrigation Need
           (Score: 0–100, Duration)
                     ↓
     Safety Interlock (Tank Level & Rain)
                     ↓
         Pump Dosing / Zone Control
                     ↓
        Real-Time SmartGrow Dashboard
```

---

## 2. Key Features

- **Genuine scikit-fuzzy AI Engine**: Not a trivial `if/else` heuristic. Employs 5 continuous input antecedents, trapezoidal/triangular membership curves, 12+ Mamdani rules, and centroid defuzzification into a 0–100 score.
- **Moisture Status Classification**: Separate classification for field sufficiency (`DRY` < 35%, `ENOUGH` 35–65%, `WET` > 65%) distinct from irrigation urgency.
- **Weather-Aware Rain Delay Interlock**: Automatically postpones pump cycles when heavy precipitation (≥8 mm) with high probability (≥70%) is forecast.
- **Hardware Reservoir Protection**: Automatically disengages pump activation when the water tank level drops below 20% to prevent cavitation damage.
- **Real vs. Demo Sensor Ingestion**: Displays clear badges (`REAL SENSOR DATA` vs `DEMO MODE`). Never misrepresents simulated values as physical hardware. Includes an in-dashboard hardware simulator to test live payload ingestion.
- **MongoDB Atlas on AWS**: Direct cloud persistence for sensors, weather snapshots, fuzzy decisions, irrigation logs, zones, and alerts with compound indexing. Resilient fallback caching ensures zero downtime if the database connection drops.
- **Interactive Multi-Zone Control**: Three distinct crop zones (Tomato, Vegetables, Chilli) with independent automatic/manual modes and animated countdown timers.

---

## 3. Supported IoT Sensors

1. **Soil Moisture Sensor**: Capacitive V2.0 (0–100%)
2. **Temperature Sensor**: DHT22 / DS18B20 (-10°C to 60°C)
3. **Humidity Sensor**: DHT22 Ambient Relative Humidity (0–100%)
4. **Rainfall Volume Gauge**: Optical / Tipping Bucket (0–300 mm)
5. **Rain Detection Plate**: Digital optical sensor (Precipitation Detected / Clear)
6. **Water Reservoir Level**: Ultrasonic HC-SR04 depth sensor (0–100%)
7. **Light Intensity Sensor**: BH1750 ambient light lux meter (0–100,000 lux)

---

## 4. MongoDB Atlas (AWS) Setup Guide

1. Sign up or log in at [MongoDB Atlas](https://www.mongodb.com/cloud/atlas).
2. Create a new Cluster and choose **AWS (Amazon Web Services)** as the Cloud Provider and select your desired region.
3. Under **Security → Database Access**, create a database user with read/write privileges. Note your username and password.
4. Under **Security → Network Access**, add your IP address (or `0.0.0.0/0` for initial cloud development access).
5. Click **Connect → Drivers → Python** and copy your connection string:
   ```text
   mongodb+srv://<username>:<password>@cluster0.abcde.mongodb.net/?retryWrites=true&w=majority
   ```
6. Paste your connection string into `.env`:
   ```bash
   MONGODB_URI=mongodb+srv://<username>:<password>@cluster0.abcde.mongodb.net/?retryWrites=true&w=majority
   MONGODB_DATABASE=smart_irrigation
   ```
7. Never commit `.env` to Git (it is listed in `.gitignore`).
8. Start the backend. Check `http://127.0.0.1:5000/api/database/status` to confirm `MongoDB Atlas: Connected`.

---

## 5. Environment Variables Configuration

Create a `.env` file based on `.env.example`:

```ini
# MongoDB Atlas (AWS Hosted)
MONGODB_URI=
MONGODB_DATABASE=smart_irrigation

# OpenWeatherMap API Key (https://openweathermap.org/api)
WEATHER_API_KEY=
WEATHER_LOCATION=Bangalore

# Flask Application Settings
SECRET_KEY=smartgrow_secure_dev_key_84f93c
PORT=5000
FLASK_ENV=development

# Sensor & Simulation Settings
DEMO_MODE=true
SENSOR_UPDATE_INTERVAL_SECONDS=5
```

---

## 6. Installation & Quick Start

### 1. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 2. Run the Automated Test Suite
```powershell
python -m unittest tests/test_all.py
```
*All 15 test cases covering fuzzy rules, rain delays, safety locks, and API contracts will execute.*

### 3. Start the Application Server
```powershell
python -m backend.app
```

### 4. Access the Web Dashboard
Open your browser and navigate to:
```text
http://127.0.0.1:5000/
```

---

## 7. REST API Documentation

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | System health check (Atlas, Weather, Demo mode) |
| `GET` | `/api/database/status` | Real-time MongoDB Atlas connection status ping |
| `GET` | `/api/sensors/latest` | Returns most recent IoT telemetry snapshot |
| `GET` | `/api/sensors` | Historical sensor readings from MongoDB Atlas |
| `POST` | `/api/sensors` | Ingest real IoT microcontroller reading |
| `POST` | `/api/demo/toggle` | Toggle between Demo Simulation and Real Hardware mode |
| `GET` | `/api/weather` | Current weather conditions (30-minute cached) |
| `GET` | `/api/weather/forecast`| 5-Day precipitation agro-forecast |
| `POST` | `/api/fuzzy/decision` | Evaluate custom fuzzy logic inputs |
| `GET` | `/api/fuzzy/latest` | Get current fuzzy recommendation |
| `GET` | `/api/irrigation/status`| Live multi-zone status and countdown timers |
| `POST` | `/api/irrigation/start` | Trigger pump start on a zone |
| `POST` | `/api/irrigation/stop` | Immediate manual safety stop |
| `POST` | `/api/irrigation/pause`| Pause / Resume running cycle |
| `POST` | `/api/irrigation/mode` | Switch zone mode (`automatic` vs `manual`) |
| `GET` | `/api/zones` | Retrieve crop profiles for all 3 zones |
| `GET` | `/api/alerts` | List system alerts |
| `POST` | `/api/alerts/resolve` | Mark an alert as resolved |
| `GET` | `/api/analytics` | Water usage statistics and time-series data |

---

## 8. Fuzzy Logic Evaluation Matrix

### Membership Universes:
- **Soil Moisture**: Dry (`0–40%`), Moderate (`30–70%`), Wet (`60–100%`)
- **Temperature**: Low (`10–25°C`), Normal (`20–35°C`), High (`30–50°C`)
- **Humidity**: Low (`0–40%`), Normal (`30–70%`), High (`60–100%`)
- **Rain Probability**: Low (`0–30%`), Medium (`20–70%`), High (`60–100%`)
- **Expected Rainfall**: None (`0–2 mm`), Light (`1–10 mm`), Heavy (`8–35 mm`)
- **Irrigation Need**: Low (`0–40`), Medium (`30–70`), High (`60–100`)

### Mandated Verification Scenarios:
1. **High Need (Dry + Hot)**: Moisture 20%, Temp 35°C, Hum 35%, Rain 5% → `Score: 84`, `HIGH`
2. **Medium Need (Normal)**: Moisture 45%, Temp 31°C, Hum 50%, Rain 10% → `Score: 50`, `MEDIUM`
3. **Low Need (Wet)**: Moisture 80%, Temp 28°C, Hum 70%, Rain 20% → `Score: 16`, `LOW`
4. **Rain Delay Priority**: Moisture 25%, Temp 30°C, Hum 60%, Rain Prob 90%, Rain 15 mm → `LOW`, Action: `DELAY IRRIGATION`
5. **Dry & Arid**: Moisture 15%, Temp 38°C, Hum 30%, Rain 5% → `Score: 84`, `HIGH`

---

## 9. Troubleshooting

- **Atlas shows `Disconnected`**: Verify your `MONGODB_URI` string in `.env` and verify your current IP is whitelisted under **Network Access** in MongoDB Atlas. The application gracefully operates using in-memory collection cache until connected.
- **Weather shows `Cached` / `Unavailable`**: OpenWeatherMap requires a valid `WEATHER_API_KEY`. Once generated, new OpenWeatherMap keys typically take 10–15 minutes to activate on their servers.
- **Port 5000 Already in Use**: Change `PORT=5001` in `.env` and restart.
