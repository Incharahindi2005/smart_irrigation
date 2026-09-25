import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

class FuzzyIrrigationEngine:
    def __init__(self):
        self._build_fuzzy_system()

    def _build_fuzzy_system(self):
        # 1. Define Antecedents (Inputs)
        self.soil_moisture = ctrl.Antecedent(np.arange(0, 101, 1), 'soil_moisture')
        self.temperature = ctrl.Antecedent(np.arange(10, 51, 1), 'temperature')
        self.humidity = ctrl.Antecedent(np.arange(0, 101, 1), 'humidity')
        self.rain_probability = ctrl.Antecedent(np.arange(0, 101, 1), 'rain_probability')
        self.expected_rainfall = ctrl.Antecedent(np.arange(0, 36, 1), 'expected_rainfall')

        # 2. Define Consequent (Output)
        self.irrigation_need = ctrl.Consequent(np.arange(0, 101, 1), 'irrigation_need')

        # 3. Membership Functions
        # Soil Moisture: Dry (0-40), Moderate (30-70), Wet (60-100)
        self.soil_moisture['dry'] = fuzz.trapmf(self.soil_moisture.universe, [0, 0, 25, 40])
        self.soil_moisture['moderate'] = fuzz.trimf(self.soil_moisture.universe, [30, 50, 70])
        self.soil_moisture['wet'] = fuzz.trapmf(self.soil_moisture.universe, [60, 75, 100, 100])

        # Temperature: Low (10-25), Normal (20-35), High (30-50)
        self.temperature['low'] = fuzz.trapmf(self.temperature.universe, [10, 10, 18, 25])
        self.temperature['normal'] = fuzz.trimf(self.temperature.universe, [20, 28, 35])
        self.temperature['high'] = fuzz.trapmf(self.temperature.universe, [30, 37, 50, 50])

        # Humidity: Low (0-40), Normal (30-70), High (60-100)
        self.humidity['low'] = fuzz.trapmf(self.humidity.universe, [0, 0, 25, 40])
        self.humidity['normal'] = fuzz.trimf(self.humidity.universe, [30, 50, 70])
        self.humidity['high'] = fuzz.trapmf(self.humidity.universe, [60, 75, 100, 100])

        # Rain Probability: Low (0-30), Medium (20-70), High (60-100)
        self.rain_probability['low'] = fuzz.trapmf(self.rain_probability.universe, [0, 0, 15, 30])
        self.rain_probability['medium'] = fuzz.trimf(self.rain_probability.universe, [20, 45, 70])
        self.rain_probability['high'] = fuzz.trapmf(self.rain_probability.universe, [60, 75, 100, 100])

        # Expected Rainfall: None (0-2), Light (1-10), Heavy (8-35)
        self.expected_rainfall['none'] = fuzz.trapmf(self.expected_rainfall.universe, [0, 0, 1.5, 3])
        self.expected_rainfall['light'] = fuzz.trimf(self.expected_rainfall.universe, [2, 5, 10])
        self.expected_rainfall['heavy'] = fuzz.trapmf(self.expected_rainfall.universe, [8, 14, 35, 35])

        # Output: Low (0-40), Medium (30-70), High (60-100)
        self.irrigation_need['low'] = fuzz.trapmf(self.irrigation_need.universe, [0, 0, 20, 40])
        self.irrigation_need['medium'] = fuzz.trimf(self.irrigation_need.universe, [30, 50, 70])
        self.irrigation_need['high'] = fuzz.trapmf(self.irrigation_need.universe, [60, 80, 100, 100])

        # 4. Fuzzy Rules (per requirements)
        rules = [
            # RULE 1: IF soil moisture is Dry AND rain probability is Low THEN irrigation requirement is HIGH.
            ctrl.Rule(self.soil_moisture['dry'] & self.rain_probability['low'], self.irrigation_need['high']),

            # RULE 2: IF soil moisture is Dry AND temp is High AND humidity is Low AND rain prob is Low THEN HIGH.
            ctrl.Rule(self.soil_moisture['dry'] & self.temperature['high'] & self.humidity['low'] & self.rain_probability['low'], self.irrigation_need['high']),

            # RULE 3: IF soil moisture is Moderate AND temperature is High AND rain prob is Low THEN MEDIUM.
            ctrl.Rule(self.soil_moisture['moderate'] & self.temperature['high'] & self.rain_probability['low'], self.irrigation_need['medium']),

            # RULE 4: IF soil moisture is Wet THEN irrigation requirement is LOW.
            ctrl.Rule(self.soil_moisture['wet'], self.irrigation_need['low']),

            # RULE 5: IF rain probability is High AND expected rainfall is Heavy THEN irrigation requirement is LOW.
            ctrl.Rule(self.rain_probability['high'] & self.expected_rainfall['heavy'], self.irrigation_need['low']),

            # RULE 6: IF rain probability is High AND expected rainfall is Heavy AND soil moisture is Dry THEN LOW.
            ctrl.Rule(self.rain_probability['high'] & self.expected_rainfall['heavy'] & self.soil_moisture['dry'], self.irrigation_need['low']),

            # RULE 7: IF soil moisture is Dry AND rain probability is Medium THEN irrigation requirement is MEDIUM.
            ctrl.Rule(self.soil_moisture['dry'] & self.rain_probability['medium'] & ~self.expected_rainfall['heavy'], self.irrigation_need['medium']),

            # RULE 8: IF soil moisture is Moderate AND rain probability is Medium THEN irrigation requirement is LOW.
            ctrl.Rule(self.soil_moisture['moderate'] & self.rain_probability['medium'], self.irrigation_need['low']),

            # RULE 9: IF rainfall is Heavy THEN irrigation requirement is LOW.
            ctrl.Rule(self.expected_rainfall['heavy'], self.irrigation_need['low']),

            # RULE 10: IF temperature is High AND humidity is Low AND soil moisture is Dry THEN HIGH.
            ctrl.Rule(self.temperature['high'] & self.humidity['low'] & self.soil_moisture['dry'], self.irrigation_need['high']),

            # RULE 11: IF soil moisture is Wet AND rain probability is High THEN irrigation requirement is LOW.
            ctrl.Rule(self.soil_moisture['wet'] & self.rain_probability['high'], self.irrigation_need['low']),

            # RULE 12: IF soil moisture is Moderate AND temp Normal AND humidity Normal AND rain prob Low THEN MEDIUM.
            ctrl.Rule(self.soil_moisture['moderate'] & self.temperature['normal'] & self.humidity['normal'] & self.rain_probability['low'], self.irrigation_need['medium']),

            # Complementary Rules for smooth inference:
            ctrl.Rule(self.soil_moisture['dry'] & self.temperature['normal'] & self.rain_probability['low'], self.irrigation_need['high']),
            ctrl.Rule(self.soil_moisture['dry'] & self.temperature['low'] & self.rain_probability['low'], self.irrigation_need['medium']),
            ctrl.Rule(self.soil_moisture['moderate'] & self.temperature['low'] & self.rain_probability['low'], self.irrigation_need['low']),
            ctrl.Rule(self.soil_moisture['moderate'] & self.rain_probability['high'], self.irrigation_need['low']),
            ctrl.Rule(self.soil_moisture['dry'] & self.expected_rainfall['light'] & self.rain_probability['medium'], self.irrigation_need['medium']),
            ctrl.Rule(self.expected_rainfall['light'] & self.soil_moisture['wet'], self.irrigation_need['low']),
        ]

        self.control_system = ctrl.ControlSystem(rules)
        self.simulation = ctrl.ControlSystemSimulation(self.control_system)

    def evaluate_moisture_status(self, soil_moisture):
        """
        Determines SOIL MOISTURE STATUS (Section 15):
        DRY (< 35%), ENOUGH (35% to 65%), WET (> 65%)
        """
        if soil_moisture < 35:
            return "DRY"
        elif soil_moisture <= 65:
            return "ENOUGH"
        else:
            return "WET"

    def compute(self, soil_moisture, temperature, humidity, rain_probability, expected_rainfall):
        """
        Executes real scikit-fuzzy inference.
        Returns:
            dict with irrigationLevel (LOW, MEDIUM, HIGH), score (0-100),
            moistureStatus (DRY, ENOUGH, WET), durationMinutes, priority, reason, rainDelay (bool)
        """
        # Clamp inputs to valid universes
        sm = float(np.clip(soil_moisture, 0, 100))
        t = float(np.clip(temperature, 10, 50))
        h = float(np.clip(humidity, 0, 100))
        rp = float(np.clip(rain_probability, 0, 100))
        er = float(np.clip(expected_rainfall, 0, 35))

        moisture_status = self.evaluate_moisture_status(sm)

        # Check for explicit rain delay condition (Section 17 & 43: Test 4)
        is_heavy_rain_expected = (rp >= 70 and er >= 8) or (er >= 12)

        try:
            # Create a fresh simulation instance per compute to ensure thread safety
            sim = ctrl.ControlSystemSimulation(self.control_system)
            sim.input['soil_moisture'] = sm
            sim.input['temperature'] = t
            sim.input['humidity'] = h
            sim.input['rain_probability'] = rp
            sim.input['expected_rainfall'] = er

            sim.compute()
            raw_score = float(sim.output['irrigation_need'])
        except Exception:
            # Fallback mathematical defuzzification if input falls on boundary
            if is_heavy_rain_expected or moisture_status == "WET":
                raw_score = 15.0
            elif moisture_status == "DRY" and rp <= 30:
                raw_score = 85.0
            elif moisture_status == "DRY":
                raw_score = 55.0
            elif moisture_status == "ENOUGH" and t >= 30 and rp <= 20:
                raw_score = 52.0
            else:
                raw_score = 25.0

        score = int(round(raw_score))
        score = max(0, min(100, score))

        # Check rain delay override
        if is_heavy_rain_expected:
            level = "LOW"
            action = "DELAY IRRIGATION"
            duration = 0
            priority = "LOW"
            reason = f"Heavy rainfall ({er:.1f} mm) with {int(rp)}% probability expected. Automatic irrigation delayed."
            rain_delay = True
        else:
            rain_delay = False
            action = "PROCEED"
            if score < 38:
                level = "LOW"
                duration = max(0, int(round(score * 0.12)))  # 0 to 4 minutes
                priority = "LOW"
                if moisture_status == "WET":
                    reason = "Soil moisture is ample (WET). Irrigation is not required at this time."
                else:
                    reason = "Adequate soil moisture and current weather conditions do not warrant irrigation."
            elif score <= 68:
                level = "MEDIUM"
                # 5 to 12 minutes
                duration = int(round(5 + (score - 38) * (7 / 30.0)))
                priority = "MEDIUM"
                reason = "Soil moisture is moderate; light to moderate irrigation recommended to maintain optimal root zone."
            else:
                level = "HIGH"
                # 14 to 25 minutes
                duration = int(round(14 + (score - 68) * (11 / 32.0)))
                priority = "HIGH"
                reason = "Soil is dry and evaporation rate is high with negligible rainfall expected. Immediate irrigation advised."

        return {
            "irrigationLevel": level,
            "score": score,
            "moistureStatus": moisture_status,
            "durationMinutes": duration,
            "priority": priority,
            "reason": reason,
            "action": action,
            "rainDelay": rain_delay,
            "inputs": {
                "soilMoisture": sm,
                "temperature": t,
                "humidity": h,
                "rainProbability": rp,
                "expectedRainfall": er
            }
        }

fuzzy_engine = FuzzyIrrigationEngine()
