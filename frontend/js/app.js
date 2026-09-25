/**
 * SMARTGROW - Smart Irrigation System
 * Frontend Application Controller
 */

// State Object
const state = {
  activePage: "dashboard",
  demoMode: true,
  isRealData: false,
  dbConnected: false,
  zones: [],
  latestSensor: null,
  latestWeather: null,
  latestFuzzy: null,
  alerts: [],
  charts: {},
  pollingInterval: null
};

// ================= INITIALIZATION =================
document.addEventListener("DOMContentLoaded", () => {
  setupNavigation();
  setupMobileMenu();
  initApp();

  // Sensible periodic polling every 4 seconds
  state.pollingInterval = setInterval(periodicUpdate, 4000);
});

async function initApp() {
  await Promise.all([
    checkDatabaseStatus(),
    fetchHealthStatus(),
    fetchSensorData(),
    fetchWeatherData(),
    fetchFuzzyDecision(),
    fetchIrrigationStatus(),
    fetchAlerts()
  ]);
  renderDashboard();
  initCharts();
}

async function periodicUpdate() {
  await Promise.all([
    fetchSensorData(),
    fetchIrrigationStatus(),
    fetchFuzzyDecision(),
    fetchAlerts()
  ]);
  updateActivePageUI();
}

// ================= NAVIGATION =================
function setupNavigation() {
  const navItems = document.querySelectorAll(".nav-item");
  navItems.forEach(item => {
    item.addEventListener("click", () => {
      const page = item.getAttribute("data-page");
      navigateToPage(page);
    });
  });
}

function navigateToPage(pageId) {
  state.activePage = pageId;

  // Update sidebar active link
  document.querySelectorAll(".nav-item").forEach(item => {
    item.classList.toggle("active", item.getAttribute("data-page") === pageId);
  });

  // Update page view visibility
  document.querySelectorAll(".page-view").forEach(view => {
    view.classList.toggle("active", view.id === `page-${pageId}`);
  });

  // Close mobile sidebar if open
  document.getElementById("sidebar").classList.remove("open");

  // Trigger charts resize or render if entering analytics
  if (pageId === "analytics") {
    setTimeout(renderAnalyticsCharts, 100);
  }
}

function setupMobileMenu() {
  const toggleBtn = document.getElementById("menuToggleBtn");
  const sidebar = document.getElementById("sidebar");
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
    });
  }
}

// ================= API CALLS & DATA FETCHING =================

// 1. Health & Database Status
async function checkDatabaseStatus() {
  try {
    const res = await fetch("/api/database/status");
    const data = await res.json();
    state.dbConnected = data.connected;

    const pill = document.getElementById("dbStatusPill");
    const text = document.getElementById("dbStatusText");
    const settingsStatus = document.getElementById("settingsDbStatus");

    if (data.connected) {
      pill.className = "status-pill status-connected";
      text.textContent = "Atlas: Connected";
      if (settingsStatus) settingsStatus.innerHTML = "<span style='color: var(--primary-green); font-weight: bold;'>● Connected (AWS Cloud)</span>";
    } else {
      pill.className = "status-pill status-disconnected";
      text.textContent = "Atlas: Disconnected";
      if (settingsStatus) settingsStatus.innerHTML = "<span style='color: var(--temp-red); font-weight: bold;'>● Disconnected (Fallback Cache Active)</span>";
    }
  } catch (err) {
    console.error("Error fetching database status:", err);
  }
}

async function fetchHealthStatus() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    state.demoMode = data.demoMode;

    const demoPill = document.getElementById("demoModePill");
    const demoText = document.getElementById("demoModeText");
    const sensorsBadge = document.getElementById("sensorsModeBadge");

    if (data.sensorSource === "REAL SENSOR DATA") {
      state.isRealData = true;
      demoPill.className = "status-pill status-real";
      demoText.textContent = "REAL SENSOR DATA";
      if (sensorsBadge) {
        sensorsBadge.className = "status-pill status-real";
        sensorsBadge.textContent = "REAL SENSOR DATA";
      }
    } else {
      state.isRealData = false;
      demoPill.className = "status-pill status-demo";
      demoText.textContent = "DEMO MODE";
      if (sensorsBadge) {
        sensorsBadge.className = "status-pill status-demo";
        sensorsBadge.textContent = "DEMO MODE";
      }
    }
  } catch (err) {
    console.error("Error fetching health status:", err);
  }
}

// 2. Demo Mode Toggle
async function toggleDemoMode() {
  try {
    const nextState = !state.demoMode;
    const res = await fetch("/api/demo/toggle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: nextState })
    });
    const data = await res.json();
    state.demoMode = data.demoMode;
    await fetchHealthStatus();
    await fetchSensorData();
  } catch (err) {
    console.error("Error toggling demo mode:", err);
  }
}

// 3. Sensors
async function fetchSensorData() {
  try {
    const res = await fetch("/api/sensors/latest");
    const data = await res.json();
    state.latestSensor = data;
    renderSensorTelemetry(data);
  } catch (err) {
    console.error("Error fetching sensors:", err);
  }
}

// Ingest simulated hardware via POST /api/sensors
async function submitHardwareSimulation() {
  const feedback = document.getElementById("simSubmitFeedback");
  feedback.textContent = "Transmitting...";
  feedback.style.color = "var(--secondary-text)";

  const payload = {
    deviceId: "sensor-001",
    soilMoisture: parseFloat(document.getElementById("simSoil").value),
    temperature: parseFloat(document.getElementById("simTemp").value),
    humidity: parseFloat(document.getElementById("simHum").value),
    waterLevel: parseFloat(document.getElementById("simWater").value),
    rainfall: parseFloat(document.getElementById("simRain").value),
    lightIntensity: parseInt(document.getElementById("simLux").value),
    rainDetected: parseFloat(document.getElementById("simRain").value) > 0.5
  };

  try {
    const res = await fetch("/api/sensors", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (res.ok) {
      feedback.textContent = "Success: Real IoT Sensor Data Stored in Atlas!";
      feedback.style.color = "var(--primary-green)";
      await fetchHealthStatus();
      await fetchSensorData();
      await fetchFuzzyDecision();
    } else {
      feedback.textContent = `Error: ${result.error}`;
      feedback.style.color = "var(--temp-red)";
    }
  } catch (err) {
    feedback.textContent = `Network error: ${err.message}`;
    feedback.style.color = "var(--temp-red)";
  }
}

// 4. Weather
async function fetchWeatherData(force = false) {
  try {
    const [curRes, fcRes] = await Promise.all([
      fetch(`/api/weather${force ? "?force=true" : ""}`),
      fetch("/api/weather/forecast")
    ]);
    const current = await curRes.json();
    const forecastData = await fcRes.json();
    state.latestWeather = current;
    renderWeather(current, forecastData.forecast);
  } catch (err) {
    console.error("Error fetching weather:", err);
  }
}

// 5. Fuzzy Decisions
async function fetchFuzzyDecision() {
  try {
    const res = await fetch("/api/fuzzy/latest");
    const data = await res.json();
    state.latestFuzzy = data;
    renderFuzzyCard(data);
  } catch (err) {
    console.error("Error fetching fuzzy decision:", err);
  }
}

// 6. Irrigation
async function fetchIrrigationStatus() {
  try {
    const res = await fetch("/api/irrigation/status");
    const data = await res.json();
    state.zones = data.zones;
    renderZones(data.zones, data.waterTankLevel);
  } catch (err) {
    console.error("Error fetching irrigation status:", err);
  }
}

// 7. Alerts
async function fetchAlerts() {
  try {
    const res = await fetch("/api/alerts?limit=15");
    const data = await res.json();
    state.alerts = data.alerts;
    renderAlerts(data.alerts);
  } catch (err) {
    console.error("Error fetching alerts:", err);
  }
}

async function resolveAlert(type) {
  try {
    await fetch("/api/alerts/resolve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type })
    });
    await fetchAlerts();
  } catch (err) {
    console.error("Error resolving alert:", err);
  }
}

// ================= RENDER FUNCTIONS =================

function renderSensorTelemetry(sensor) {
  if (!sensor) return;

  // Helper for status badge
  const sm = sensor.soilMoisture;
  let smStatus = "ENOUGH";
  let smBadgeClass = "badge-enough";
  if (sm < 35) {
    smStatus = "DRY";
    smBadgeClass = "badge-dry";
  } else if (sm > 65) {
    smStatus = "WET";
    smBadgeClass = "badge-wet";
  }

  // Dashboard metric cards
  const elSm = document.getElementById("cardSoilMoisture");
  const elSmStat = document.getElementById("cardSoilStatus");
  if (elSm) elSm.textContent = sm.toFixed(1);
  if (elSmStat) {
    elSmStat.textContent = smStatus;
    elSmStat.className = `metric-status-badge ${smBadgeClass}`;
  }

  const elTemp = document.getElementById("cardTemperature");
  const elTempStat = document.getElementById("cardTempStatus");
  if (elTemp) elTemp.textContent = sensor.temperature.toFixed(1);
  if (elTempStat) {
    elTempStat.textContent = sensor.temperature >= 35 ? "HIGH" : (sensor.temperature < 20 ? "LOW" : "NORMAL");
    elTempStat.className = `metric-status-badge ${sensor.temperature >= 35 ? 'badge-high' : 'badge-normal'}`;
  }

  const elHum = document.getElementById("cardHumidity");
  if (elHum) elHum.textContent = Math.round(sensor.humidity);

  const elTank = document.getElementById("cardWaterTank");
  const elTankStat = document.getElementById("cardTankStatus");
  if (elTank) elTank.textContent = sensor.waterLevel.toFixed(1);
  if (elTankStat) {
    if (sensor.waterLevel < 20) {
      elTankStat.textContent = "LOW (<20%)";
      elTankStat.className = "metric-status-badge badge-dry";
    } else {
      elTankStat.textContent = "GOOD";
      elTankStat.className = "metric-status-badge badge-good";
    }
  }

  // Sensors page metrics
  const sSm = document.getElementById("sensSoilMoisture");
  const sSmStat = document.getElementById("sensSoilStatus");
  if (sSm) sSm.textContent = sm.toFixed(1);
  if (sSmStat) sSmStat.textContent = smStatus;

  const sTemp = document.getElementById("sensTemperature");
  const sTempStat = document.getElementById("sensTempStatus");
  if (sTemp) sTemp.textContent = sensor.temperature.toFixed(1);
  if (sTempStat) sTempStat.textContent = sensor.temperature >= 35 ? "HIGH" : "NORMAL";

  const sHum = document.getElementById("sensHumidity");
  if (sHum) sHum.textContent = sensor.humidity.toFixed(1);

  const sRain = document.getElementById("sensRainfall");
  if (sRain) sRain.textContent = sensor.rainfall.toFixed(1);

  const sRainDet = document.getElementById("sensRainDetected");
  const sRainDetStat = document.getElementById("sensRainSensorStatus");
  if (sRainDet) sRainDet.textContent = sensor.rainDetected ? "RAIN DETECTED" : "NO RAIN";
  if (sRainDetStat) sRainDetStat.textContent = sensor.rainDetected ? "PRECIPITATION" : "CLEAR";

  const sTank = document.getElementById("sensWaterLevel");
  const sTankStat = document.getElementById("sensWaterStatus");
  if (sTank) sTank.textContent = sensor.waterLevel.toFixed(1);
  if (sTankStat) {
    sTankStat.textContent = sensor.waterLevel < 20 ? "CRITICAL LOW (<20%)" : "GOOD (>20%)";
    sTankStat.style.color = sensor.waterLevel < 20 ? "var(--temp-red)" : "var(--primary-green)";
  }

  const sLux = document.getElementById("sensLightIntensity");
  if (sLux) sLux.textContent = sensor.lightIntensity;

  // Stream table in dashboard
  const streamBody = document.getElementById("telemetryStreamBody");
  if (streamBody) {
    streamBody.innerHTML = `
      <tr><td><i class="fa-solid fa-droplet" style="color: #b45309;"></i> Soil Moisture</td><td><strong>${sm.toFixed(1)}%</strong></td><td><span class="metric-status-badge ${smBadgeClass}">${smStatus}</span></td></tr>
      <tr><td><i class="fa-solid fa-temperature-high" style="color: var(--temp-red);"></i> Temperature</td><td><strong>${sensor.temperature.toFixed(1)}°C</strong></td><td><span class="metric-status-badge ${sensor.temperature >= 35 ? 'badge-high' : 'badge-normal'}">${sensor.temperature >= 35 ? 'HIGH' : 'NORMAL'}</span></td></tr>
      <tr><td><i class="fa-solid fa-water" style="color: var(--water-blue);"></i> Humidity</td><td><strong>${Math.round(sensor.humidity)}%</strong></td><td><span class="metric-status-badge badge-normal">OPTIMAL</span></td></tr>
      <tr><td><i class="fa-solid fa-database" style="color: #1d4ed8;"></i> Water Tank</td><td><strong>${sensor.waterLevel.toFixed(1)}%</strong></td><td><span class="metric-status-badge ${sensor.waterLevel < 20 ? 'badge-dry' : 'badge-good'}">${sensor.waterLevel < 20 ? 'LOW' : 'GOOD'}</span></td></tr>
      <tr><td><i class="fa-solid fa-sun" style="color: #a16207;"></i> Ambient Light</td><td><strong>${sensor.lightIntensity} lux</strong></td><td><span class="metric-status-badge badge-normal">ACTIVE</span></td></tr>
    `;
  }
}

function renderWeather(current, forecast) {
  if (!current) return;

  // Dashboard weather cards
  const elRainProb = document.getElementById("cardRainProb");
  const elRainStat = document.getElementById("cardRainStatus");
  if (elRainProb) elRainProb.textContent = current.rainProbability;
  if (elRainStat) {
    elRainStat.textContent = current.rainProbability > 60 ? "HIGH" : (current.rainProbability > 25 ? "MEDIUM" : "LOW");
    elRainStat.className = `metric-status-badge ${current.rainProbability > 60 ? 'badge-high' : 'badge-low'}`;
  }

  // Weather page hero
  const wLoc = document.getElementById("weatherLocationName");
  if (wLoc) wLoc.textContent = current.location || "Configured Region";

  const wTemp = document.getElementById("weatherMainTemp");
  if (wTemp) wTemp.textContent = current.temperature.toFixed(1);

  const wCond = document.getElementById("weatherCondition");
  if (wCond) wCond.textContent = `${current.condition} – ${current.description || ''}`;

  const wRainProb = document.getElementById("weatherRainProb");
  if (wRainProb) wRainProb.textContent = current.rainProbability;

  const wExpRain = document.getElementById("weatherExpRain");
  if (wExpRain) wExpRain.textContent = current.expectedRainfall.toFixed(1);

  const wHum = document.getElementById("weatherHumidity");
  if (wHum) wHum.textContent = current.humidity;

  const wWind = document.getElementById("weatherWind");
  if (wWind) wWind.textContent = current.windSpeed.toFixed(1);

  // Weather advisory banner (Section 29)
  const advBanner = document.getElementById("rainAdvisoryBanner");
  if (advBanner) {
    if (current.rainProbability >= 65 || current.expectedRainfall >= 5) {
      advBanner.style.display = "flex";
      advBanner.className = "advisory-banner alert-warning";
      document.getElementById("advisoryTitle").textContent = "IRRIGATION MAY BE DELAYED (PRECIPITATION EXPECTED)";
      document.getElementById("advisoryText").textContent = `High rain probability (${current.rainProbability}%) with ${current.expectedRainfall} mm forecast. Fuzzy engine will delay irrigation to conserve water.`;
    } else {
      advBanner.style.display = "none";
    }
  }

  // Forecast cards
  const fcContainer = document.getElementById("forecastCardsContainer");
  if (fcContainer && forecast) {
    fcContainer.innerHTML = forecast.map(day => `
      <div class="forecast-card">
        <div class="forecast-day">${day.day}</div>
        <div style="font-size: 11px; color: var(--secondary-text);">${day.date}</div>
        <div class="forecast-icon"><i class="fa-solid fa-cloud-sun"></i></div>
        <div class="forecast-temps">${day.tempMax}° / ${day.tempMin}°</div>
        <div class="forecast-rain"><i class="fa-solid fa-droplet"></i> ${day.rainProbability}% (${day.expectedRainfall}mm)</div>
      </div>
    `).join("");
  }
}

function renderFuzzyCard(decision) {
  if (!decision) return;

  const level = decision.irrigationLevel || "MEDIUM";
  const score = decision.score !== undefined ? decision.score : 58;
  const status = decision.moistureStatus || "ENOUGH";
  const duration = decision.durationMinutes !== undefined ? decision.durationMinutes : 8;
  const priority = decision.priority || "MEDIUM";
  const reason = decision.reason || "Soil moisture requires moderate irrigation.";

  // Dashboard AI Card
  const cardIrrig = document.getElementById("cardIrrigationLevel");
  const cardScore = document.getElementById("cardScoreBadge");
  if (cardIrrig) cardIrrig.textContent = level;
  if (cardScore) cardScore.textContent = `SCORE: ${score}`;

  const badge = document.getElementById("aiLevelBadge");
  if (badge) {
    badge.textContent = level;
    badge.className = `ai-level-badge level-${level.toLowerCase()}`;
  }

  const scoreNum = document.getElementById("aiScoreNum");
  if (scoreNum) scoreNum.textContent = score;

  const needle = document.getElementById("gaugeNeedle");
  if (needle) needle.style.left = `${score}%`;

  const reasonEl = document.getElementById("aiReasonText");
  if (reasonEl) reasonEl.textContent = reason;

  const aiMoisture = document.getElementById("aiMoistureVal");
  if (aiMoisture && decision.inputs) aiMoisture.textContent = `${decision.inputs.soilMoisture.toFixed(1)}%`;

  const aiStatus = document.getElementById("aiMoistureStatus");
  if (aiStatus) aiStatus.textContent = status;

  const aiRain = document.getElementById("aiRainProb");
  if (aiRain && decision.inputs) aiRain.textContent = `${Math.round(decision.inputs.rainProbability)}%`;

  const aiExp = document.getElementById("aiExpRain");
  if (aiExp && decision.inputs) aiExp.textContent = `${decision.inputs.expectedRainfall.toFixed(1)} mm`;

  const aiDur = document.getElementById("aiDuration");
  if (aiDur) aiDur.textContent = `${duration} minutes`;

  const aiPrio = document.getElementById("aiPriority");
  if (aiPrio) aiPrio.textContent = priority;

  // Fuzzy Intelligence Page
  const resBadge = document.getElementById("fuzzyResultBadge");
  if (resBadge) {
    resBadge.textContent = level;
    resBadge.className = `metric-status-badge badge-${level.toLowerCase()}`;
  }

  const resScore = document.getElementById("fuzzyResultScore");
  if (resScore) resScore.textContent = `${score} / 100`;

  const resMoist = document.getElementById("fuzzyResultMoisture");
  if (resMoist) resMoist.textContent = status;

  const resDur = document.getElementById("fuzzyResultDuration");
  if (resDur) resDur.textContent = `${duration} minutes`;

  const resPrio = document.getElementById("fuzzyResultPriority");
  if (resPrio) resPrio.textContent = priority;

  const resAct = document.getElementById("fuzzyResultAction");
  if (resAct) resAct.textContent = decision.action || "PROCEED";

  const resReas = document.getElementById("fuzzyResultReason");
  if (resReas) resReas.textContent = reason;

  // Visual Membership States
  const memSoilText = document.getElementById("fuzzyMemSoilText");
  const memSoilFill = document.getElementById("fuzzyMemSoilFill");
  if (memSoilText && decision.inputs) {
    memSoilText.textContent = `${status} (${decision.inputs.soilMoisture}%)`;
    memSoilFill.style.width = `${decision.inputs.soilMoisture}%`;
  }

  const memTempText = document.getElementById("fuzzyMemTempText");
  const memTempFill = document.getElementById("fuzzyMemTempFill");
  if (memTempText && decision.inputs) {
    const t = decision.inputs.temperature;
    memTempText.textContent = `${t >= 35 ? 'HIGH' : (t < 20 ? 'LOW' : 'NORMAL')} (${t}°C)`;
    memTempFill.style.width = `${((t - 10) / 40) * 100}%`;
  }

  const memRainText = document.getElementById("fuzzyMemRainText");
  const memRainFill = document.getElementById("fuzzyMemRainFill");
  if (memRainText && decision.inputs) {
    const rp = decision.inputs.rainProbability;
    memRainText.textContent = `${rp > 60 ? 'HIGH' : (rp > 25 ? 'MEDIUM' : 'LOW')} (${rp}%)`;
    memRainFill.style.width = `${rp}%`;
  }

  const memOutText = document.getElementById("fuzzyMemOutText");
  const memOutFill = document.getElementById("fuzzyMemOutFill");
  if (memOutText) {
    memOutText.textContent = `${level} (Score: ${score})`;
    memOutFill.style.width = `${score}%`;
  }
}

function renderZones(zones, waterLevel) {
  if (!zones) return;

  // Water tank safety warning on irrigation page
  const tankWarn = document.getElementById("tankSafetyWarning");
  if (tankWarn) {
    tankWarn.style.display = (waterLevel < 20) ? "flex" : "none";
  }

  // Dashboard Zone summary
  const dashContainer = document.getElementById("dashboardZonesContainer");
  if (dashContainer) {
    dashContainer.innerHTML = zones.map(z => `
      <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; background: #f8fafc; border: 1px solid var(--border-color); border-radius: var(--radius-sm);">
        <div>
          <strong style="font-size: 13px;">${z.name}</strong>
          <div style="font-size: 11px; color: var(--secondary-text);">Crop: ${z.crop} | Moisture: ${z.soilMoisture}% (${z.moistureStatus})</div>
        </div>
        <div style="text-align: right;">
          <span class="zone-status-tag tag-${z.status}">${z.status.toUpperCase()}</span>
          ${z.status === 'running' ? `<div style="font-size: 11px; font-weight: 700; color: var(--water-blue); margin-top: 2px;">${z.formattedRemaining}</div>` : ''}
        </div>
      </div>
    `).join("");
  }

  // Irrigation Page Zone Cards (Section 19 & 20)
  const irrigContainer = document.getElementById("irrigationZonesContainer");
  if (irrigContainer) {
    irrigContainer.innerHTML = zones.map(z => `
      <div class="zone-card ${z.status === 'running' ? 'running' : ''}">
        <div class="zone-header">
          <div>
            <div class="zone-title">${z.name}</div>
            <div class="zone-crop"><i class="fa-solid fa-seedling" style="color: var(--primary-green);"></i> Crop: ${z.crop}</div>
          </div>
          <span class="zone-status-tag tag-${z.status}">${z.status}</span>
        </div>

        <table class="zone-stats-table">
          <tr><td>Soil Moisture</td><td><strong>${z.soilMoisture}%</strong> (<span class="metric-status-badge badge-${z.moistureStatus.toLowerCase()}">${z.moistureStatus}</span>)</td></tr>
          <tr><td>Mode</td><td><strong style="text-transform: capitalize;">${z.mode}</strong></td></tr>
          <tr><td>Irrigation Level</td><td><strong style="color: var(--primary-green);">${z.irrigationLevel}</strong></td></tr>
          <tr><td>Recommended Duration</td><td><strong>${z.durationMinutes} min</strong></td></tr>
        </table>

        <!-- Countdown Display -->
        <div class="countdown-box">
          REMAINING: ${z.formattedRemaining || '00:00'}
        </div>

        <!-- Controls (Start, Pause, Stop, Mode Toggle) -->
        <div class="zone-controls">
          ${z.status === 'running' ? `
            <button class="btn btn-warning btn-sm" onclick="pauseZone('${z.zoneId}')"><i class="fa-solid fa-pause"></i> Pause</button>
            <button class="btn btn-danger btn-sm" onclick="stopZone('${z.zoneId}')"><i class="fa-solid fa-stop"></i> Stop</button>
          ` : (z.status === 'paused' ? `
            <button class="btn btn-primary btn-sm" onclick="pauseZone('${z.zoneId}')"><i class="fa-solid fa-play"></i> Resume</button>
            <button class="btn btn-danger btn-sm" onclick="stopZone('${z.zoneId}')"><i class="fa-solid fa-stop"></i> Stop</button>
          ` : `
            <button class="btn btn-primary btn-sm" onclick="startZone('${z.zoneId}', ${z.durationMinutes})"><i class="fa-solid fa-play"></i> Start (${z.durationMinutes}m)</button>
            <button class="btn btn-outline btn-sm" onclick="toggleZoneMode('${z.zoneId}', '${z.mode === 'automatic' ? 'manual' : 'automatic'}')">
              Mode: ${z.mode === 'automatic' ? 'Auto' : 'Manual'}
            </button>
          `)}
        </div>
      </div>
    `).join("");
  }

  // Zones Profile Page
  const profContainer = document.getElementById("zonesProfilesContainer");
  if (profContainer) {
    profContainer.innerHTML = zones.map(z => `
      <div class="card">
        <div class="card-title">
          <span><i class="fa-solid fa-layer-group" style="color: var(--primary-green);"></i> ${z.name}</span>
          <span class="metric-status-badge badge-good">Healthy</span>
        </div>
        <p style="font-size: 13px; color: var(--secondary-text); margin-bottom: 12px;">Cultivation profile and threshold metrics for high-yield precision farming.</p>
        <div class="detail-row" style="margin-bottom: 8px;">
          <span class="detail-label">Crop Type:</span>
          <span class="detail-val">${z.crop}</span>
        </div>
        <div class="detail-row" style="margin-bottom: 8px;">
          <span class="detail-label">Current Soil Moisture:</span>
          <span class="detail-val">${z.soilMoisture}%</span>
        </div>
        <div class="detail-row" style="margin-bottom: 8px;">
          <span class="detail-label">Target Moisture Range:</span>
          <span class="detail-val">40% – 65% (ENOUGH)</span>
        </div>
        <div class="detail-row">
          <span class="detail-label">Automation Controller:</span>
          <span class="detail-val">${z.mode.toUpperCase()}</span>
        </div>
      </div>
    `).join("");
  }
}

function renderAlerts(alerts) {
  const badge = document.getElementById("alertCountBadge");
  const activeAlerts = alerts.filter(a => !a.resolved);
  if (badge) badge.textContent = activeAlerts.length;

  const container = document.getElementById("alertsListContainer");
  if (!container) return;

  if (alerts.length === 0) {
    container.innerHTML = `<div style="padding: 24px; text-align: center; color: var(--secondary-text);">No alerts recorded in MongoDB Atlas. System operating normally.</div>`;
    return;
  }

  container.innerHTML = alerts.map(a => {
    let severityColor = "var(--primary-green)";
    let badgeClass = "badge-good";
    if (a.severity === "CRITICAL") {
      severityColor = "var(--temp-red)";
      badgeClass = "badge-dry";
    } else if (a.severity === "WARNING") {
      severityColor = "var(--warning-orange)";
      badgeClass = "badge-medium";
    } else if (a.severity === "INFO") {
      severityColor = "var(--water-blue)";
      badgeClass = "badge-wet";
    }

    return `
      <div style="display: flex; align-items: center; justify-content: space-between; padding: 14px; border-bottom: 1px solid var(--border-color); background: ${a.resolved ? '#f8fafc' : '#ffffff'}; opacity: ${a.resolved ? '0.7' : '1'};">
        <div style="display: flex; align-items: center; gap: 14px;">
          <i class="fa-solid fa-triangle-exclamation" style="font-size: 20px; color: ${severityColor};"></i>
          <div>
            <div style="display: flex; align-items: center; gap: 8px;">
              <strong style="font-size: 13px;">${a.type}</strong>
              <span class="metric-status-badge ${badgeClass}">${a.severity}</span>
              ${a.resolved ? '<span class="metric-status-badge badge-normal">RESOLVED</span>' : ''}
            </div>
            <div style="font-size: 12px; color: var(--secondary-text); margin-top: 2px;">${a.message}</div>
            <div style="font-size: 10px; color: #94a3b8; margin-top: 2px;">${new Date(a.timestamp).toLocaleString()}</div>
          </div>
        </div>
        ${!a.resolved ? `
          <button class="btn btn-outline btn-sm" onclick="resolveAlert('${a.type}')"><i class="fa-solid fa-check"></i> Resolve</button>
        ` : ''}
      </div>
    `;
  }).join("");
}

// ================= ZONE CONTROL ACTIONS =================

async function startZone(zoneId, durationMinutes) {
  try {
    const res = await fetch("/api/irrigation/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zoneId, durationMinutes, mode: "manual" })
    });
    const data = await res.json();
    if (!res.ok) {
      alert(`Irrigation Error: ${data.error}`);
    }
    await fetchIrrigationStatus();
  } catch (err) {
    alert(`Failed to trigger start: ${err.message}`);
  }
}

async function stopZone(zoneId) {
  try {
    await fetch("/api/irrigation/stop", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zoneId })
    });
    await fetchIrrigationStatus();
  } catch (err) {
    console.error("Error stopping zone:", err);
  }
}

async function pauseZone(zoneId) {
  try {
    await fetch("/api/irrigation/pause", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zoneId })
    });
    await fetchIrrigationStatus();
  } catch (err) {
    console.error("Error pausing zone:", err);
  }
}

async function toggleZoneMode(zoneId, mode) {
  try {
    await fetch("/api/irrigation/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zoneId, mode })
    });
    await fetchIrrigationStatus();
  } catch (err) {
    console.error("Error setting mode:", err);
  }
}

function quickStartRecommended() {
  if (state.latestFuzzy) {
    const duration = state.latestFuzzy.durationMinutes || 8;
    startZone("zone-01", duration);
    navigateToPage("irrigation");
  }
}

// ================= FUZZY SIMULATOR =================

function updateSliderLabels() {
  document.getElementById("sliderValSoil").textContent = `${document.getElementById("sliderSoil").value}%`;
  document.getElementById("sliderValTemp").textContent = `${document.getElementById("sliderTemp").value}°C`;
  document.getElementById("sliderValHum").textContent = `${document.getElementById("sliderHum").value}%`;
  document.getElementById("sliderValRain").textContent = `${document.getElementById("sliderRain").value}%`;
  document.getElementById("sliderValExpRain").textContent = `${document.getElementById("sliderExpRain").value} mm`;
}

async function runCustomFuzzyTest() {
  const payload = {
    soilMoisture: parseFloat(document.getElementById("sliderSoil").value),
    temperature: parseFloat(document.getElementById("sliderTemp").value),
    humidity: parseFloat(document.getElementById("sliderHum").value),
    rainProbability: parseFloat(document.getElementById("sliderRain").value),
    expectedRainfall: parseFloat(document.getElementById("sliderExpRain").value)
  };

  try {
    const res = await fetch("/api/fuzzy/decision", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const decision = await res.json();
    state.latestFuzzy = decision;
    renderFuzzyCard(decision);
  } catch (err) {
    console.error("Error evaluating fuzzy test:", err);
  }
}

// ================= ANALYTICS & CHARTS =================

async function initCharts() {
  await renderAnalyticsCharts();
}

async function renderAnalyticsCharts() {
  try {
    const res = await fetch("/api/analytics");
    const data = await res.json();

    // Update water saving summary cards
    if (data.waterStats) {
      document.getElementById("statsUsedToday").textContent = data.waterStats.usedToday.replace(' L', '');
      document.getElementById("statsUsedWeek").textContent = data.waterStats.usedWeek.replace(' L', '');
      document.getElementById("statsUsedMonth").textContent = data.waterStats.usedMonth.replace(' L', '');
      document.getElementById("statsSaved").textContent = data.waterStats.savedEstimate.replace(' L', '');
    }

    const history = data.sensorHistory || [];
    const labels = history.map((s, idx) => {
      const dt = new Date(s.timestamp);
      return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    });

    // 1. Soil Moisture Chart
    const ctxSm = document.getElementById("chartMoisture");
    if (ctxSm) {
      if (state.charts.sm) state.charts.sm.destroy();
      state.charts.sm = new Chart(ctxSm, {
        type: 'line',
        data: {
          labels: labels,
          datasets: [{
            label: 'Soil Moisture (%)',
            data: history.map(s => s.soilMoisture),
            borderColor: '#16a34a',
            backgroundColor: 'rgba(22, 163, 74, 0.1)',
            fill: true,
            tension: 0.3
          }]
        },
        options: { responsive: true, scales: { y: { min: 0, max: 100 } } }
      });
    }

    // 2. Temp & Humidity Chart
    const ctxTh = document.getElementById("chartTempHum");
    if (ctxTh) {
      if (state.charts.th) state.charts.th.destroy();
      state.charts.th = new Chart(ctxTh, {
        type: 'line',
        data: {
          labels: labels,
          datasets: [
            {
              label: 'Temperature (°C)',
              data: history.map(s => s.temperature),
              borderColor: '#ef4444',
              tension: 0.3
            },
            {
              label: 'Humidity (%)',
              data: history.map(s => s.humidity),
              borderColor: '#3b82f6',
              tension: 0.3
            }
          ]
        },
        options: { responsive: true }
      });
    }

    // 3. Rain Prob & Rainfall
    const ctxRain = document.getElementById("chartRain");
    if (ctxRain) {
      if (state.charts.rain) state.charts.rain.destroy();
      state.charts.rain = new Chart(ctxRain, {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [
            {
              label: 'Rainfall (mm)',
              data: history.map(s => s.rainfall),
              backgroundColor: '#3b82f6'
            }
          ]
        },
        options: { responsive: true }
      });
    }

    // 4. Water Tank & Fuzzy Score
    const ctxTs = document.getElementById("chartTankScore");
    if (ctxTs) {
      if (state.charts.ts) state.charts.ts.destroy();
      state.charts.ts = new Chart(ctxTs, {
        type: 'line',
        data: {
          labels: labels,
          datasets: [
            {
              label: 'Water Tank Level (%)',
              data: history.map(s => s.waterLevel),
              borderColor: '#0284c7',
              tension: 0.3
            }
          ]
        },
        options: { responsive: true, scales: { y: { min: 0, max: 100 } } }
      });
    }
  } catch (err) {
    console.error("Error rendering charts:", err);
  }
}

function setChartFilter(range, btn) {
  document.querySelectorAll("#page-analytics .btn-outline").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  renderAnalyticsCharts();
}

function renderDashboard() {
  if (state.latestSensor) renderSensorTelemetry(state.latestSensor);
  if (state.latestWeather) renderWeather(state.latestWeather);
  if (state.latestFuzzy) renderFuzzyCard(state.latestFuzzy);
  if (state.zones) renderZones(state.zones, state.latestSensor ? state.latestSensor.waterLevel : 80);
}

function updateActivePageUI() {
  if (state.activePage === "dashboard") renderDashboard();
  else if (state.activePage === "sensors" && state.latestSensor) renderSensorTelemetry(state.latestSensor);
  else if (state.activePage === "irrigation" && state.zones) renderZones(state.zones, state.latestSensor ? state.latestSensor.waterLevel : 80);
  else if (state.activePage === "analytics") renderAnalyticsCharts();
}
