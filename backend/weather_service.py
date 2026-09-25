import logging
import time
from datetime import datetime, timezone, timedelta
import requests
from backend.config import config
from backend.database import db_manager

logger = logging.getLogger("smartgrow.weather")

class WeatherService:
    def __init__(self):
        self.api_key = config.WEATHER_API_KEY
        self.location = config.WEATHER_LOCATION or "Bangalore"
        self._cache_timeout = 1800  # 30 minutes in seconds
        self._last_fetch_time = 0
        self._cached_current = None
        self._cached_forecast = None
        self._is_live = False
        self._status_message = "Initializing"

    def fetch_weather(self, force=False):
        now = time.time()
        # Return cached if within cache window and not forced
        if not force and self._cached_current and (now - self._last_fetch_time < self._cache_timeout):
            return self._cached_current

        if not self.api_key:
            self._status_message = "Weather API key not configured in .env"
            self._is_live = False
            return self._get_fallback_weather()

        try:
            # 1. Fetch Current Weather from OpenWeatherMap
            current_url = f"https://api.openweathermap.org/data/2.5/weather?q={self.location}&units=metric&appid={self.api_key}"
            res_cur = requests.get(current_url, timeout=4)
            
            # 2. Fetch 5-Day / 3-Hour Forecast
            forecast_url = f"https://api.openweathermap.org/data/2.5/forecast?q={self.location}&units=metric&appid={self.api_key}"
            res_fc = requests.get(forecast_url, timeout=4)

            if res_cur.status_code == 200 and res_fc.status_code == 200:
                cur_data = res_cur.json()
                fc_data = res_fc.json()

                # Process current weather
                temp = round(cur_data["main"]["temp"], 1)
                humidity = cur_data["main"]["humidity"]
                wind = round(cur_data.get("wind", {}).get("speed", 0) * 3.6, 1) # m/s to km/h
                clouds = cur_data.get("clouds", {}).get("all", 0)
                condition = cur_data["weather"][0]["main"] if cur_data.get("weather") else "Clear"
                description = cur_data["weather"][0]["description"].title() if cur_data.get("weather") else "Clear Sky"
                icon = cur_data["weather"][0].get("icon", "01d") if cur_data.get("weather") else "01d"

                # Process next forecast segment for rain probability and expected rainfall
                next_segment = fc_data.get("list", [{}])[0]
                pop = round(next_segment.get("pop", 0) * 100) # Probability of Precipitation (0 to 1) -> %
                expected_rain = round(next_segment.get("rain", {}).get("3h", 0), 1)

                current_weather = {
                    "location": f"{cur_data.get('name', self.location)}, {cur_data.get('sys', {}).get('country', '')}".strip(', '),
                    "temperature": temp,
                    "humidity": humidity,
                    "condition": condition,
                    "description": description,
                    "rainProbability": pop,
                    "expectedRainfall": expected_rain,
                    "windSpeed": wind,
                    "cloudCoverage": clouds,
                    "icon": icon,
                    "isLive": True,
                    "statusMessage": "Live OpenWeatherMap data",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }

                # Process 5-day daily forecast summary
                daily_forecasts = self._process_daily_forecast(fc_data.get("list", []))

                self._cached_current = current_weather
                self._cached_forecast = daily_forecasts
                self._last_fetch_time = now
                self._is_live = True
                self._status_message = "Live OpenWeatherMap feed active"

                # Persist to MongoDB
                db_manager.insert_weather(current_weather)

                return current_weather
            else:
                self._is_live = False
                self._status_message = f"Weather API error: HTTP {res_cur.status_code}"
                return self._get_fallback_weather()

        except Exception as e:
            logger.warning(f"Failed to fetch live weather: {e}")
            self._is_live = False
            self._status_message = "Weather service unreachable"
            return self._get_fallback_weather()

    def _process_daily_forecast(self, forecast_list):
        days = {}
        for entry in forecast_list:
            dt_txt = entry.get("dt_txt", "")
            if not dt_txt:
                continue
            date_str = dt_txt.split(" ")[0]
            if date_str not in days:
                days[date_str] = {
                    "date": date_str,
                    "temps": [],
                    "humidities": [],
                    "pops": [],
                    "rain": 0.0,
                    "conditions": [],
                    "icons": []
                }
            days[date_str]["temps"].append(entry["main"]["temp"])
            days[date_str]["humidities"].append(entry["main"]["humidity"])
            days[date_str]["pops"].append(entry.get("pop", 0) * 100)
            days[date_str]["rain"] += entry.get("rain", {}).get("3h", 0)
            if entry.get("weather"):
                days[date_str]["conditions"].append(entry["weather"][0]["main"])
                days[date_str]["icons"].append(entry["weather"][0]["icon"])

        daily_list = []
        for d, val in list(days.items())[:5]:
            # Day name
            dt_obj = datetime.strptime(d, "%Y-%m-%d")
            day_name = dt_obj.strftime("%A")
            avg_temp = round(sum(val["temps"]) / len(val["temps"]), 1)
            max_temp = round(max(val["temps"]), 1)
            min_temp = round(min(val["temps"]), 1)
            avg_hum = round(sum(val["humidities"]) / len(val["humidities"]))
            max_pop = round(max(val["pops"])) if val["pops"] else 0
            condition = max(set(val["conditions"]), key=val["conditions"].count) if val["conditions"] else "Clear"
            icon = val["icons"][0] if val["icons"] else "01d"

            daily_list.append({
                "date": d,
                "day": day_name,
                "temperature": avg_temp,
                "tempMax": max_temp,
                "tempMin": min_temp,
                "humidity": avg_hum,
                "rainProbability": max_pop,
                "expectedRainfall": round(val["rain"], 1),
                "condition": condition,
                "icon": icon,
                "isLive": self._is_live
            })
        return daily_list

    def _get_fallback_weather(self):
        # 1. Try to fetch the most recent entry stored in MongoDB Atlas
        latest_stored = db_manager.get_latest_weather()
        if latest_stored:
            latest_stored["isLive"] = False
            latest_stored["statusMessage"] = "Cached from previous database record"
            return latest_stored

        # 2. Transparent fallback with realistic climatological defaults
        now = datetime.now(timezone.utc)
        fallback = {
            "location": self.location,
            "temperature": 29.5,
            "humidity": 58,
            "condition": "Partly Cloudy",
            "description": "Scattered Clouds",
            "rainProbability": 15,
            "expectedRainfall": 0.0,
            "windSpeed": 11.2,
            "cloudCoverage": 35,
            "icon": "02d",
            "isLive": False,
            "statusMessage": self._status_message or "Weather data unavailable",
            "timestamp": now.isoformat()
        }
        return fallback

    def get_forecast(self):
        if self._cached_forecast and (time.time() - self._last_fetch_time < self._cache_timeout):
            return self._cached_forecast

        # If live fetch didn't create forecast, generate 5-day baseline
        today = datetime.now(timezone.utc)
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        fc = []
        temps = [30.0, 31.5, 29.0, 28.5, 32.0]
        pops = [15, 20, 45, 10, 5]
        rains = [0.0, 0.0, 2.5, 0.0, 0.0]
        conditions = ["Partly Cloudy", "Clear", "Light Rain", "Sunny", "Sunny"]
        icons = ["02d", "01d", "10d", "01d", "01d"]

        for i in range(5):
            cur_date = today + timedelta(days=i)
            fc.append({
                "date": cur_date.strftime("%Y-%m-%d"),
                "day": "Today" if i == 0 else ("Tomorrow" if i == 1 else days[cur_date.weekday()]),
                "temperature": temps[i],
                "tempMax": round(temps[i] + 3.0, 1),
                "tempMin": round(temps[i] - 4.0, 1),
                "humidity": 55 + (i * 2),
                "rainProbability": pops[i],
                "expectedRainfall": rains[i],
                "condition": conditions[i],
                "icon": icons[i],
                "isLive": self._is_live
            })
        self._cached_forecast = fc
        return fc

    def get_status(self):
        return {
            "available": self._is_live or (self._cached_current is not None),
            "isLive": self._is_live,
            "location": self.location,
            "statusMessage": self._status_message,
            "lastUpdated": datetime.fromtimestamp(self._last_fetch_time, timezone.utc).isoformat() if self._last_fetch_time else None
        }

weather_service = WeatherService()
