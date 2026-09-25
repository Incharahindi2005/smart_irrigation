import logging
from datetime import datetime, timezone
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError, ConfigurationError
from backend.config import config

logger = logging.getLogger("smartgrow.database")

class DatabaseManager:
    def __init__(self):
        self.client = None
        self.db = None
        self.connected = False
        self.error_message = None
        # In-memory fallback storage when Atlas is not yet configured or disconnected
        self._memory_store = {
            "sensors": [],
            "weather": [],
            "fuzzy_decisions": [],
            "irrigation": [],
            "zones": [],
            "alerts": [],
            "users": [],
            "system_logs": []
        }
        self.initialize_connection()

    def initialize_connection(self):
        uri = config.MONGODB_URI
        if not uri:
            self.connected = False
            self.error_message = "MONGODB_URI not configured in .env"
            logger.warning("MongoDB URI not set. Operating in fallback mode. Atlas is Disconnected.")
            self._seed_default_data()
            return False

        try:
            # Set short timeout to avoid blocking startup if network/cluster is slow
            self.client = MongoClient(uri, serverSelectionTimeoutMS=3000, connectTimeoutMS=3000)
            # Verify actual connection with ping
            self.client.admin.command("ping")
            self.db = self.client[config.MONGODB_DATABASE]
            self.connected = True
            self.error_message = None
            logger.info("Successfully connected to MongoDB Atlas on AWS.")
            self._create_indexes()
            self._seed_default_data()
            return True
        except (ConnectionFailure, ServerSelectionTimeoutError, ConfigurationError, Exception) as e:
            self.connected = False
            self.error_message = str(e)
            logger.error(f"Failed to connect to MongoDB Atlas: {e}")
            self._seed_default_data()
            return False

    def check_connection(self):
        """Perform an active ping to verify connection health."""
        if not config.MONGODB_URI:
            self.connected = False
            self.error_message = "MONGODB_URI not configured in .env"
            return False

        if not self.client:
            return self.initialize_connection()

        try:
            self.client.admin.command("ping")
            self.connected = True
            self.error_message = None
            return True
        except Exception as e:
            self.connected = False
            self.error_message = str(e)
            return False

    def get_status(self):
        """Return accurate connection state for the health and database status APIs."""
        is_live = self.check_connection()
        return {
            "connected": is_live,
            "provider": "MongoDB Atlas",
            "cloud": "AWS",
            "database": config.MONGODB_DATABASE,
            "status": "Connected" if is_live else "Disconnected",
            "error": self.error_message if not is_live else None,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    def _create_indexes(self):
        if not self.connected or self.db is None:
            return

        try:
            # sensors: deviceId + timestamp
            self.db.sensors.create_index([("deviceId", ASCENDING), ("timestamp", DESCENDING)])
            # weather: forecastDate + timestamp
            self.db.weather.create_index([("forecastDate", ASCENDING), ("timestamp", DESCENDING)])
            # fuzzy_decisions: timestamp
            self.db.fuzzy_decisions.create_index([("timestamp", DESCENDING)])
            # irrigation: zoneId + startedAt
            self.db.irrigation.create_index([("zoneId", ASCENDING), ("startedAt", DESCENDING)])
            # alerts: timestamp
            self.db.alerts.create_index([("timestamp", DESCENDING)])
            logger.info("MongoDB Atlas indexes verified/created.")
        except Exception as e:
            logger.warning(f"Could not build indexes on Atlas: {e}")

    def _seed_default_data(self):
        default_zones = [
            {
                "zoneId": "zone-01",
                "name": "Zone 01 – Tomato Field",
                "crop": "Tomato",
                "soilMoisture": 42,
                "moistureStatus": "ENOUGH",
                "mode": "automatic",
                "status": "idle",
                "lastIrrigation": None,
                "currentDurationRemaining": 0
            },
            {
                "zoneId": "zone-02",
                "name": "Zone 02 – Vegetable Field",
                "crop": "Vegetables",
                "soilMoisture": 52,
                "moistureStatus": "ENOUGH",
                "mode": "automatic",
                "status": "idle",
                "lastIrrigation": None,
                "currentDurationRemaining": 0
            },
            {
                "zoneId": "zone-03",
                "name": "Zone 03 – Chilli Field",
                "crop": "Chilli",
                "soilMoisture": 36,
                "moistureStatus": "ENOUGH",
                "mode": "automatic",
                "status": "idle",
                "lastIrrigation": None,
                "currentDurationRemaining": 0
            }
        ]

        default_users = [
            {
                "username": "admin",
                "name": "Administrator",
                "role": "Admin",
                "email": "admin@smartgrow.io"
            },
            {
                "username": "operator",
                "name": "Komal",
                "role": "Field Operator",
                "email": "operator@smartgrow.io"
            }
        ]

        # Seed in Atlas if empty
        if self.connected and self.db is not None:
            try:
                if self.db.zones.count_documents({}) == 0:
                    self.db.zones.insert_many(default_zones)
                if self.db.users.count_documents({}) == 0:
                    self.db.users.insert_many(default_users)
            except Exception as e:
                logger.error(f"Error seeding MongoDB Atlas: {e}")

        # Always seed in-memory store as backup
        if not self._memory_store["zones"]:
            self._memory_store["zones"] = [dict(z) for z in default_zones]
        if not self._memory_store["users"]:
            self._memory_store["users"] = [dict(u) for u in default_users]

    # --- Collection access wrappers ---

    def insert_sensor(self, doc):
        doc = dict(doc)
        if "timestamp" not in doc:
            doc["timestamp"] = datetime.now(timezone.utc).isoformat()
        if self.connected and self.db is not None:
            try:
                self.db.sensors.insert_one(doc)
            except Exception as e:
                logger.error(f"MongoDB Atlas insert_sensor error: {e}")
        # Keep in memory cache (max 200 items)
        self._memory_store["sensors"].insert(0, doc)
        if len(self._memory_store["sensors"]) > 200:
            self._memory_store["sensors"].pop()
        return doc

    def get_latest_sensor(self):
        if self.connected and self.db is not None:
            try:
                latest = self.db.sensors.find_one(sort=[("timestamp", DESCENDING)])
                if latest:
                    latest.pop("_id", None)
                    return latest
            except Exception as e:
                logger.error(f"MongoDB Atlas get_latest_sensor error: {e}")
        if self._memory_store["sensors"]:
            item = dict(self._memory_store["sensors"][0])
            item.pop("_id", None)
            return item
        return None

    def get_sensors_history(self, limit=50):
        if self.connected and self.db is not None:
            try:
                cursor = self.db.sensors.find().sort("timestamp", DESCENDING).limit(limit)
                results = []
                for doc in cursor:
                    doc.pop("_id", None)
                    results.append(doc)
                return results
            except Exception as e:
                logger.error(f"MongoDB Atlas get_sensors_history error: {e}")
        results = [dict(x) for x in self._memory_store["sensors"][:limit]]
        for r in results:
            r.pop("_id", None)
        return results

    def insert_weather(self, doc):
        doc = dict(doc)
        if "timestamp" not in doc:
            doc["timestamp"] = datetime.now(timezone.utc).isoformat()
        if self.connected and self.db is not None:
            try:
                self.db.weather.insert_one(doc)
            except Exception as e:
                logger.error(f"MongoDB Atlas insert_weather error: {e}")
        self._memory_store["weather"].insert(0, doc)
        if len(self._memory_store["weather"]) > 100:
            self._memory_store["weather"].pop()
        return doc

    def get_latest_weather(self):
        if self.connected and self.db is not None:
            try:
                latest = self.db.weather.find_one(sort=[("timestamp", DESCENDING)])
                if latest:
                    latest.pop("_id", None)
                    return latest
            except Exception as e:
                logger.error(f"MongoDB Atlas get_latest_weather error: {e}")
        if self._memory_store["weather"]:
            item = dict(self._memory_store["weather"][0])
            item.pop("_id", None)
            return item
        return None

    def insert_fuzzy_decision(self, doc):
        doc = dict(doc)
        if "timestamp" not in doc:
            doc["timestamp"] = datetime.now(timezone.utc).isoformat()
        if self.connected and self.db is not None:
            try:
                self.db.fuzzy_decisions.insert_one(doc)
            except Exception as e:
                logger.error(f"MongoDB Atlas insert_fuzzy_decision error: {e}")
        self._memory_store["fuzzy_decisions"].insert(0, doc)
        if len(self._memory_store["fuzzy_decisions"]) > 100:
            self._memory_store["fuzzy_decisions"].pop()
        return doc

    def get_latest_fuzzy_decision(self):
        if self.connected and self.db is not None:
            try:
                latest = self.db.fuzzy_decisions.find_one(sort=[("timestamp", DESCENDING)])
                if latest:
                    latest.pop("_id", None)
                    return latest
            except Exception as e:
                logger.error(f"MongoDB Atlas get_latest_fuzzy_decision error: {e}")
        if self._memory_store["fuzzy_decisions"]:
            item = dict(self._memory_store["fuzzy_decisions"][0])
            item.pop("_id", None)
            return item
        return None

    def get_fuzzy_history(self, limit=30):
        if self.connected and self.db is not None:
            try:
                cursor = self.db.fuzzy_decisions.find().sort("timestamp", DESCENDING).limit(limit)
                results = []
                for doc in cursor:
                    doc.pop("_id", None)
                    results.append(doc)
                return results
            except Exception as e:
                logger.error(f"MongoDB Atlas get_fuzzy_history error: {e}")
        results = [dict(x) for x in self._memory_store["fuzzy_decisions"][:limit]]
        for r in results:
            r.pop("_id", None)
        return results

    def insert_irrigation_event(self, doc):
        doc = dict(doc)
        if "startedAt" not in doc or not doc["startedAt"]:
            doc["startedAt"] = datetime.now(timezone.utc).isoformat()
        if self.connected and self.db is not None:
            try:
                res = self.db.irrigation.insert_one(doc)
                doc["_id"] = str(res.inserted_id)
            except Exception as e:
                logger.error(f"MongoDB Atlas insert_irrigation_event error: {e}")
        self._memory_store["irrigation"].insert(0, doc)
        return doc

    def update_irrigation_event(self, zone_id, update_fields):
        if self.connected and self.db is not None:
            try:
                self.db.irrigation.update_one(
                    {"zoneId": zone_id, "status": "running"},
                    {"$set": update_fields}
                )
            except Exception as e:
                logger.error(f"MongoDB Atlas update_irrigation_event error: {e}")
        for event in self._memory_store["irrigation"]:
            if event.get("zoneId") == zone_id and event.get("status") in ("running", "paused"):
                event.update(update_fields)
                break

    def get_irrigation_history(self, limit=50):
        if self.connected and self.db is not None:
            try:
                cursor = self.db.irrigation.find().sort("startedAt", DESCENDING).limit(limit)
                results = []
                for doc in cursor:
                    doc.pop("_id", None)
                    results.append(doc)
                return results
            except Exception as e:
                logger.error(f"MongoDB Atlas get_irrigation_history error: {e}")
        results = [dict(x) for x in self._memory_store["irrigation"][:limit]]
        for r in results:
            r.pop("_id", None)
        return results

    def get_zones(self):
        if self.connected and self.db is not None:
            try:
                cursor = self.db.zones.find()
                results = []
                for doc in cursor:
                    doc.pop("_id", None)
                    results.append(doc)
                if results:
                    return results
            except Exception as e:
                logger.error(f"MongoDB Atlas get_zones error: {e}")
        return [dict(z) for z in self._memory_store["zones"]]

    def update_zone(self, zone_id, update_fields):
        if self.connected and self.db is not None:
            try:
                self.db.zones.update_one({"zoneId": zone_id}, {"$set": update_fields})
            except Exception as e:
                logger.error(f"MongoDB Atlas update_zone error: {e}")
        for zone in self._memory_store["zones"]:
            if zone["zoneId"] == zone_id:
                zone.update(update_fields)
                break

    def insert_alert(self, doc):
        doc = dict(doc)
        if "timestamp" not in doc:
            doc["timestamp"] = datetime.now(timezone.utc).isoformat()
        if "resolved" not in doc:
            doc["resolved"] = False
        if self.connected and self.db is not None:
            try:
                self.db.alerts.insert_one(doc)
            except Exception as e:
                logger.error(f"MongoDB Atlas insert_alert error: {e}")
        self._memory_store["alerts"].insert(0, doc)
        if len(self._memory_store["alerts"]) > 100:
            self._memory_store["alerts"].pop()
        return doc

    def get_alerts(self, limit=30, unresolved_only=False):
        if self.connected and self.db is not None:
            try:
                query = {"resolved": False} if unresolved_only else {}
                cursor = self.db.alerts.find(query).sort("timestamp", DESCENDING).limit(limit)
                results = []
                for doc in cursor:
                    doc.pop("_id", None)
                    results.append(doc)
                return results
            except Exception as e:
                logger.error(f"MongoDB Atlas get_alerts error: {e}")
        filtered = self._memory_store["alerts"]
        if unresolved_only:
            filtered = [a for a in filtered if not a.get("resolved", False)]
        results = [dict(a) for a in filtered[:limit]]
        for r in results:
            r.pop("_id", None)
        return results

    def resolve_alert(self, message_or_type):
        if self.connected and self.db is not None:
            try:
                self.db.alerts.update_many(
                    {"$or": [{"type": message_or_type}, {"message": message_or_type}], "resolved": False},
                    {"$set": {"resolved": True, "resolvedAt": datetime.now(timezone.utc).isoformat()}}
                )
            except Exception as e:
                logger.error(f"MongoDB Atlas resolve_alert error: {e}")
        for alert in self._memory_store["alerts"]:
            if alert.get("type") == message_or_type or alert.get("message") == message_or_type:
                alert["resolved"] = True
                alert["resolvedAt"] = datetime.now(timezone.utc).isoformat()

    def insert_log(self, level, module, message):
        log_doc = {
            "level": level,
            "module": module,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        if self.connected and self.db is not None:
            try:
                self.db.system_logs.insert_one(log_doc)
            except Exception:
                pass
        self._memory_store["system_logs"].insert(0, log_doc)
        if len(self._memory_store["system_logs"]) > 200:
            self._memory_store["system_logs"].pop()

db_manager = DatabaseManager()
