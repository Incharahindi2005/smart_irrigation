import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
load_dotenv(BASE_DIR / ".env")

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "smartgrow_default_secret_key_2026")
    MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
    MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "smart_irrigation").strip()
    WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "").strip()
    WEATHER_LOCATION = os.getenv("WEATHER_LOCATION", "Bangalore").strip()
    PORT = int(os.getenv("PORT", 5000))
    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() in ("true", "1", "yes")
    SENSOR_UPDATE_INTERVAL_SECONDS = int(os.getenv("SENSOR_UPDATE_INTERVAL_SECONDS", 5))

config = Config()
