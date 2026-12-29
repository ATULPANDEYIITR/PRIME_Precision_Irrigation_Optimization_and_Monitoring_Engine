(() => {
  "use strict";
  const form = document.getElementById("scenario-form");
  const button = document.getElementById("calculate-button");
  const errorBox = document.getElementById("form-error");
  const cropSelect = document.getElementById("crop-name");
  const apiState = document.getElementById("api-state");
  const apiStateText = document.getElementById("api-state-text");
  const numberFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });
  const oneDecimal = (value) => numberFormat.format(value);
  const byId = (id) => document.getElementById(id);

  function setApiState(online) {
    apiState.classList.toggle("offline", !online);
    apiStateText.textContent = online ? "Engine connected" : "Engine unavailable";
  }

  async function checkHealth() {
    try {
      const response = await fetch("/api/health", { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error("Health check failed");
      const data = await response.json();
      setApiState(data.status === "ok");
      return data.status === "ok";
    } catch (_) {
      setApiState(false);
      return false;
    }
  }

  function readPayload() {
    const payload = {};
    [
      "area_ha", "eto_mm_day", "crop_coefficient", "root_depth_m",
      "available_water_mm_m", "allowable_depletion_pct",
      "current_depletion_pct", "efficiency_pct", "effective_rain_mm"
    ].forEach((name) => { payload[name] = Number(form.elements[name].value); });
    payload.crop_name = cropSelect.value;
    return payload;
  }

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }
  function clearError() {
    errorBox.textContent = "";
    errorBox.hidden = true;
  }

  function renderRecommendation(result) {
    const irrigate = result.status === "irrigate_now";
    byId("recommendation-card").classList.toggle("is-monitor", !irrigate);
    byId("recommendation-status").textContent = irrigate ? "ACTION REQUIRED" : "WITHIN THRESHOLD";
    byId("recommendation-title").textContent = result.status_label;
    byId("recommendation-message").textContent = result.message;
    byId("metric-et").textContent = oneDecimal(result.crop_et_mm_day);
    byId("metric-taw").textContent = oneDecimal(result.total_available_water_mm);
    byId("metric-volume").textContent = oneDecimal(result.gross_volume_m3);
    byId("balance-depletion").textContent = oneDecimal(result.projected_depletion_mm) + " mm";
    byId("balance-trigger").textContent = oneDecimal(result.readily_available_water_mm) + " mm";
    byId("depth-net").textContent = oneDecimal(result.net_irrigation_mm) + " mm";
    byId("depth-gross").textContent = oneDecimal(result.gross_irrigation_mm) + " mm";
    byId("depth-days").textContent = result.days_to_trigger === null
      ? "Not projected" : result.days_to_trigger === 0 ? "Now" : oneDecimal(result.days_to_trigger) + " days";
    const total = Math.max(result.total_available_water_mm, 0.01);
    const depletionPct = Math.min(100, Math.max(0, result.projected_depletion_mm / total * 100));
    const thresholdPct = Math.min(100, Math.max(0, result.readily_available_water_mm / total * 100));
    byId("balance-fill").style.width = depletionPct + "%";
    byId("balance-marker").style.left = "calc(" + thresholdPct + "% - 1px)";
    byId("balance-insight").textContent = irrigate
      ? "Projected depletion is at or above the management trigger. The model estimates a gross application of " + oneDecimal(result.gross_irrigation_mm) + " mm."
      : "The projected root-zone deficit remains below the trigger. Reassess after the next weather update or soil-moisture reading.";
    const assumptions = byId("assumptions-list");
    assumptions.replaceChildren();
    result.assumptions.forEach((item, index) => {
      const row = document.createElement("div");
      row.className = "assumption-item";
      const number = document.createElement("span");
      number.textContent = String(index + 1).padStart(2, "0");
      const text = document.createElement("p");
      text.textContent = item;
      row.append(number, text);
      assumptions.append(row);
    });
    document.title = "PRIME | " + cropSelect.value + " irrigation plan";
  }

  async function calculate(event) {
    if (event) event.preventDefault();
    clearError();
    if (!form.reportValidity()) return;
    button.disabled = true;
    button.querySelector("span:first-child").textContent = "Calculating…";
    try {
      const response = await fetch("/api/recommendation", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(readPayload())
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "The engine could not calculate this scenario.");
      renderRecommendation(data);
      setApiState(true);
      window.dispatchEvent(new Event("prime:run-saved"));
    } catch (error) {
      showError(error instanceof Error ? error.message : "Unable to reach the irrigation engine.");
      setApiState(false);
    } finally {
      button.disabled = false;
      button.querySelector("span:first-child").textContent = "Calculate irrigation plan";
    }
  }


  const zoneList = byId("zone-list");
  const zonePlanForm = byId("zone-plan-form");
  const addZoneButton = byId("add-zone-button");
  const planButton = byId("plan-button");
  const planError = byId("plan-error");
  const exportPlanButton = byId("export-plan-button");
  let nextZoneNumber = 0;
  let latestPlan = null;

  const zoneFieldDefinitions = [
    ["area_ha", "Field area", "ha", 0.01, 100000, 0.01],
    ["eto_mm_day", "Reference ET0", "mm/day", 0, 30, 0.1],
    ["crop_coefficient", "Crop coefficient Kc", "Kc", 0.1, 2.5, 0.01],
    ["root_depth_m", "Effective root depth", "m", 0.05, 3, 0.05],
    ["available_water_mm_m", "Available water capacity", "mm/m", 20, 300, 1],
    ["current_depletion_pct", "Current depletion", "% TAW", 0, 100, 1],
    ["allowable_depletion_pct", "Management trigger", "% TAW", 10, 80, 1],
    ["efficiency_pct", "Application efficiency", "%", 30, 100, 1],
    ["effective_rain_mm", "Effective rainfall", "mm", 0, 500, 0.1]
  ];

  function createZoneCard(values) {
    nextZoneNumber += 1;
    const card = document.createElement("section");
    card.className = "zone-card";
    card.dataset.zoneId = "zone-" + nextZoneNumber;
    const heading = document.createElement("div");
    heading.className = "zone-card-heading";
    const titleGroup = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = "FIELD ZONE " + String(nextZoneNumber).padStart(2, "0");
    const subtitle = document.createElement("span");
    subtitle.textContent = "Editable crop and soil profile";
    titleGroup.append(title, subtitle);
    const remove = document.createElement("button");
    remove.className = "zone-remove-button";
    remove.type = "button";
    remove.dataset.removeZone = "true";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", "Remove field zone " + nextZoneNumber);
    heading.append(titleGroup, remove);
    const identity = document.createElement("div");
    identity.className = "zone-identity-grid";
    identity.innerHTML = `
      <label class="zone-field"><span>Zone name</span><input type="text" data-field="zone_name" maxlength="60" required></label>
      <label class="zone-field"><span>Crop profile</span><select data-field="crop_name">
        <option value="Wheat" data-kc="1.15">Wheat</option><option value="Maize" data-kc="1.20">Maize</option>
        <option value="Cotton" data-kc="1.15">Cotton</option><option value="Tomato" data-kc="1.15">Tomato</option>
        <option value="Vegetables" data-kc="1.05">Vegetables</option><option value="Sugarcane" data-kc="1.25">Sugarcane</option>
      </select></label>
      <label class="zone-field"><span>Operator priority</span><select data-field="priority">
        <option value="1">1 · Low</option><option value="2">2</option><option value="3">3 · Normal</option><option value="4">4</option><option value="5">5 · Highest</option>
      </select></label>`;
    const stage = document.createElement("div");
    stage.className = "zone-stage-grid";
    stage.innerHTML = [
      '<label class="zone-field"><span>Current crop stage</span><select data-field="crop_stage">',
      '<option value="initial">Initial</option><option value="development">Development</option>',
      '<option value="mid_season">Mid-season</option><option value="late_season">Late-season</option>',
      '<option value="harvest">Harvest</option><option value="unknown">Unspecified</option></select></label>',
      '<label class="zone-field"><span>Stage change</span><select data-field="stage_change_day">',
      '<option value="">No change in 7 days</option><option value="1">From Day 1</option>',
      '<option value="2">From Day 2</option><option value="3">From Day 3</option>',
      '<option value="4">From Day 4</option><option value="5">From Day 5</option>',
      '<option value="6">From Day 6</option><option value="7">From Day 7</option></select></label>',
      '<label class="zone-field"><span>Next crop stage</span><select data-field="next_crop_stage">',
      '<option value="development">Development</option><option value="mid_season">Mid-season</option>',
      '<option value="late_season">Late-season</option><option value="harvest">Harvest</option>',
      '<option value="initial">Initial</option></select></label>',
      '<label class="zone-field"><span>Next stage Kc</span><input data-field="next_crop_coefficient" type="number" min="0.1" max="2.5" step="0.01" value="0.9"></label>'
    ].join("");
    stage.querySelector('[data-field="crop_stage"]').value = values.crop_stage || "mid_season";
    stage.querySelector('[data-field="stage_change_day"]').value = values.stage_change_day ? String(values.stage_change_day) : "";
    stage.querySelector('[data-field="next_crop_stage"]').value = values.next_crop_stage || "late_season";
    stage.querySelector('[data-field="next_crop_coefficient"]').value = String(values.next_crop_coefficient ?? 0.9);
    const fields = document.createElement("div");
    fields.className = "zone-fields-grid";
    zoneFieldDefinitions.forEach(([key, label, unit, min, max, step]) => {
      const wrapper = document.createElement("label");
      wrapper.className = "zone-field";
      const caption = document.createElement("span");
      caption.textContent = label;
      const inputWrap = document.createElement("div");
      inputWrap.className = "zone-input-wrap";
      const input = document.createElement("input");
      input.type = "number";
      input.dataset.field = key;
      input.min = String(min);
      input.max = String(max);
      input.step = String(step);
      input.required = true;
      input.value = String(values[key]);
      const unitLabel = document.createElement("small");
      unitLabel.textContent = unit;
      inputWrap.append(input, unitLabel);
      wrapper.append(caption, inputWrap);
      fields.append(wrapper);
    });
    card.append(heading, identity, stage, fields);
    syncStageControls(card);
    card.querySelector('[data-field="zone_name"]').value = values.zone_name;
    card.querySelector('[data-field="crop_name"]').value = values.crop_name;
    card.querySelector('[data-field="priority"]').value = String(values.priority);
    zoneList.append(card);
    updateZoneControls();
    return card;
  }


  const forecastForm = byId("forecast-form");
  const forecastButton = byId("forecast-button");
  const forecastError = byId("forecast-error");
  const weatherList = byId("weather-forecast-list");
  const exportForecastButton = byId("export-forecast-button");
  let latestForecast = null;

  function syncStageControls(card) {
    const stageDay = card.querySelector('[data-field="stage_change_day"]');
    const nextStage = card.querySelector('[data-field="next_crop_stage"]');
    const nextKc = card.querySelector('[data-field="next_crop_coefficient"]');
    const active = Boolean(stageDay && stageDay.value);
    nextStage.required = active;
    nextKc.required = active;
    nextStage.disabled = !active;
    nextKc.disabled = !active;
  }

  function makeWeatherInput(dayIndex, field, label, value, max, step) {
    const wrapper = document.createElement("label");
    wrapper.className = "forecast-weather-field";
    const caption = document.createElement("span");
    caption.textContent = label;
    const input = document.createElement("input");
    input.type = "number";
    input.min = "0";
    input.max = String(max);
    input.step = String(step);
    input.required = true;
    input.value = String(value);
    input.dataset.weatherField = field;
    input.dataset.dayIndex = String(dayIndex);
    input.setAttribute("aria-label", "Day " + dayIndex + " " + label);
    wrapper.append(caption, input);
    return wrapper;
  }

  function buildWeatherInputs() {
    const etoValues = [5.2, 5.3, 5.0, 4.8, 5.1, 5.4, 5.2];
    const rainValues = [0, 0, 2, 0, 0, 1, 0];
    for (let day = 1; day <= 7; day += 1) {
      const row = document.createElement("div");
      row.className = "forecast-weather-row";
      const label = document.createElement("strong");
      label.textContent = "DAY " + String(day).padStart(2, "0");
      row.append(label);
      row.append(
        makeWeatherInput(day, "eto_mm_day", "ET₀ · mm/day", etoValues[day - 1], 30, 0.1),
        makeWeatherInput(day, "effective_rain_mm", "Effective rain · mm", rainValues[day - 1], 500, 0.1)
      );
      weatherList.append(row);
    }
  }

  function buildForecastPayload() {
    const zones = Array.from(zoneList.querySelectorAll(".zone-card")).map((card) => {
      const zone = { zone_id: card.dataset.zoneId };
      card.querySelectorAll("[data-field]").forEach((field) => {
        const key = field.dataset.field;
        if (["eto_mm_day", "effective_rain_mm"].includes(key)) return;
        if (key === "stage_change_day" && !field.value) return;
        if (["next_crop_stage", "next_crop_coefficient"].includes(key)
          && !card.querySelector('[data-field="stage_change_day"]').value) return;
        zone[key] = field.type === "number"
          ? Number(field.value)
          : key === "priority" || key === "stage_change_day"
            ? Number.parseInt(field.value, 10) : field.value;
      });
      return zone;
    });
    const weatherDays = Array.from(weatherList.querySelectorAll(".forecast-weather-row")).map((row, index) => {
      const day = { day_index: index + 1 };
      row.querySelectorAll("[data-weather-field]").forEach((field) => {
        day[field.dataset.weatherField] = Number(field.value);
      });
      return day;
    });
    return { zones, weather_days: weatherDays };
  }

  function renderForecast(data) {
    latestForecast = data;
    byId("forecast-status").textContent = data.forecast_status.replaceAll("_", " ").toUpperCase();
    byId("forecast-summary-title").textContent = data.forecast_status === "immediate_attention"
      ? "One or more zones need immediate review"
      : data.forecast_status === "trigger_expected"
        ? "A trigger is projected within the next seven days"
        : data.forecast_status === "approaching"
          ? "Some zones are approaching their management trigger"
          : "No zone is projected to reach its trigger";
    byId("forecast-summary-message").textContent = data.message;
    byId("forecast-immediate").textContent = String(data.immediate_zone_count);
    byId("forecast-expected").textContent = String(data.trigger_within_horizon_zone_count);
    byId("forecast-approaching").textContent = String(data.approaching_zone_count);
    byId("forecast-volume").textContent = oneDecimal(data.recommended_gross_volume_m3);

    const zoneBody = byId("forecast-zone-body");
    zoneBody.replaceChildren();
    data.zones.forEach((zone) => {
      const row = document.createElement("tr");
      addTableCell(row, zone.zone_name);
      addTableCell(row, zone.crop_stage.replaceAll("_", " "));
      addTableCell(row, zone.trigger_day_label || "Not within horizon");
      addTableCell(row, oneDecimal(zone.final_projected_depletion_pct) + "%");
      addTableCell(row, oneDecimal(zone.recommended_gross_volume_m3) + " m³");
      addTableCell(row, zone.risk_status.replaceAll("_", " "), "table-status");
      zoneBody.append(row);
    });

    const dayBody = byId("forecast-day-body");
    dayBody.replaceChildren();
    data.daily_outlook.forEach((day) => {
      const weather = data.weather_days[day.day_index - 1];
      const row = document.createElement("tr");
      addTableCell(row, day.day_label);
      addTableCell(row, oneDecimal(weather.eto_mm_day) + " mm");
      addTableCell(row, oneDecimal(weather.effective_rain_mm) + " mm");
      addTableCell(row, day.zones_at_or_above_trigger);
      addTableCell(row, day.newly_triggered_zones);
      addTableCell(row, oneDecimal(day.new_trigger_volume_m3) + " m³");
      dayBody.append(row);
    });
    byId("forecast-assumptions").textContent = data.assumptions.join(" ");
    exportForecastButton.disabled = data.zones.length === 0;
  }

  async function generateForecast(event) {
    if (event) event.preventDefault();
    forecastError.hidden = true;
    forecastError.textContent = "";
    if (!forecastForm.reportValidity() || !zonePlanForm.reportValidity()) return;
    forecastButton.disabled = true;
    forecastButton.querySelector("span:first-child").textContent = "Projecting water balance…";
    try {
      const response = await fetch("/api/forecast", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(buildForecastPayload())
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "The forecast could not be calculated.");
      renderForecast(data);
      setApiState(true);
      window.dispatchEvent(new Event("prime:run-saved"));
    } catch (error) {
      forecastError.textContent = error instanceof Error ? error.message : "Unable to reach the forecast engine.";
      forecastError.hidden = false;
      setApiState(false);
    } finally {
      forecastButton.disabled = false;
      forecastButton.querySelector("span:first-child").textContent = "Run seven-day outlook";
    }
  }

  function exportForecastCsv() {
    if (!latestForecast || !latestForecast.zones.length) return;
    const columns = [
      "zone_id", "zone_name", "crop_name", "crop_stage", "day_index",
      "crop_coefficient_used", "eto_mm_day", "crop_et_mm_day", "effective_rain_mm",
      "projected_depletion_mm", "projected_depletion_pct", "trigger_threshold_mm", "status"
    ];
    const quote = (value) => '"' + String(value ?? "").replaceAll('"', '""') + '"';
    const lines = [columns.join(",")];
    latestForecast.zones.forEach((zone) => {
      zone.daily.forEach((day) => {
        const values = {
          zone_id: zone.zone_id, zone_name: zone.zone_name, crop_name: zone.crop_name,
          crop_stage: day.crop_stage, ...day
        };
        lines.push(columns.map((column) => quote(values[column])).join(","));
      });
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "prime-seven-day-water-outlook.csv";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  forecastForm.addEventListener("submit", generateForecast);
  exportForecastButton.addEventListener("click", exportForecastCsv);
  zoneList.addEventListener("change", (event) => {
    if (event.target.matches('[data-field="stage_change_day"]')) {
      syncStageControls(event.target.closest(".zone-card"));
    }
  });
  buildWeatherInputs();

  function updateZoneControls() {
    const count = zoneList.children.length;
    byId("zone-count").textContent = count + " / 30 zones";
    addZoneButton.disabled = count >= 30;
    zoneList.querySelectorAll(".zone-remove-button").forEach((button) => {
      button.disabled = count <= 1;
    });
  }

  function buildPlanPayload() {
    const [startHour, startMinute] = byId("plan-start-time").value.split(":").map(Number);
    const zones = Array.from(zoneList.querySelectorAll(".zone-card")).map((card) => {
      const zone = { zone_id: card.dataset.zoneId };
      card.querySelectorAll("[data-field]").forEach((field) => {
        const key = field.dataset.field;
        if (["crop_stage", "stage_change_day", "next_crop_stage", "next_crop_coefficient"].includes(key)) return;
        zone[key] = field.tagName === "SELECT" && key === "priority"
          ? Number.parseInt(field.value, 10)
          : field.type === "number" ? Number(field.value) : field.value;
      });
      return zone;
    });
    return {
      zones,
      water_budget_m3: Number(byId("plan-water-budget").value),
      pump_capacity_m3_per_hour: Number(byId("plan-pump-capacity").value),
      operating_start_hour: startHour + startMinute / 60,
      operating_hours: Number(byId("plan-operating-hours").value)
    };
  }

  function addTableCell(row, value, className) {
    const cell = document.createElement("td");
    if (className) cell.className = className;
    cell.textContent = value === null || value === undefined ? "—" : String(value);
    row.append(cell);
  }

  function renderPlan(data) {
    latestPlan = data;
    const statusLabel = data.plan_status.replaceAll("_", " ").toUpperCase();
    byId("plan-status").textContent = statusLabel;
    byId("plan-summary-title").textContent = data.plan_status === "fully_scheduled"
      ? "All triggered zones fit the operating plan"
      : data.plan_status === "no_irrigation_required"
        ? "No zone currently needs scheduled irrigation"
        : "Resource constraints require allocation";
    byId("plan-summary-message").textContent = data.message;
    byId("plan-requested").textContent = oneDecimal(data.requested_volume_m3);
    byId("plan-scheduled").textContent = oneDecimal(data.scheduled_volume_m3);
    byId("plan-unallocated").textContent = oneDecimal(data.unallocated_volume_m3);
    byId("plan-capacity").textContent = oneDecimal(data.pump_window_capacity_m3);
    const utilization = data.schedulable_capacity_m3 > 0
      ? Math.min(100, data.scheduled_volume_m3 / data.schedulable_capacity_m3 * 100) : 0;
    byId("capacity-fill").style.width = utilization + "%";
    byId("capacity-caption-value").textContent = oneDecimal(data.capacity_utilization_pct) + "% of available capacity";
    const scheduleBody = byId("plan-schedule-body");
    scheduleBody.replaceChildren();
    if (!data.schedule.length) {
      const row = document.createElement("tr");
      addTableCell(row, "No zones were allocated water in this plan.", "table-empty");
      const cell = row.firstElementChild;
      cell.colSpan = 6;
      scheduleBody.append(row);
    } else {
      data.schedule.forEach((task) => {
        const row = document.createElement("tr");
        addTableCell(row, task.sequence);
        addTableCell(row, task.zone_name);
        addTableCell(row, task.start_time + "–" + task.end_time);
        addTableCell(row, task.duration_hours);
        addTableCell(row, oneDecimal(task.allocated_volume_m3) + " m³");
        addTableCell(row, task.status.replaceAll("_", " "), "table-status");
        scheduleBody.append(row);
      });
    }
    const zoneBody = byId("plan-zone-body");
    zoneBody.replaceChildren();
    data.zones.forEach((zone) => {
      const row = document.createElement("tr");
      addTableCell(row, zone.zone_name);
      addTableCell(row, zone.priority);
      addTableCell(row, oneDecimal(zone.requested_volume_m3) + " m³");
      addTableCell(row, oneDecimal(zone.allocated_volume_m3) + " m³");
      addTableCell(row, oneDecimal(zone.unallocated_volume_m3) + " m³");
      addTableCell(row, zone.plan_status.replaceAll("_", " "), "table-status");
      zoneBody.append(row);
    });
    byId("plan-assumptions").textContent = data.assumptions.join(" ");
    exportPlanButton.disabled = data.schedule.length === 0;
  }

  async function generatePlan(event) {
    if (event) event.preventDefault();
    planError.hidden = true;
    planError.textContent = "";
    if (!zonePlanForm.reportValidity()) return;
    planButton.disabled = true;
    planButton.querySelector("span:first-child").textContent = "Building schedule…";
    try {
      const response = await fetch("/api/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(buildPlanPayload())
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "The planner could not build this schedule.");
      renderPlan(data);
      setApiState(true);
      window.dispatchEvent(new Event("prime:run-saved"));
    } catch (error) {
      planError.textContent = error instanceof Error ? error.message : "Unable to reach the planning engine.";
      planError.hidden = false;
      setApiState(false);
    } finally {
      planButton.disabled = false;
      planButton.querySelector("span:first-child").textContent = "Generate daily schedule";
    }
  }

  function exportPlanCsv() {
    if (!latestPlan || !latestPlan.schedule.length) return;
    const columns = [
      "sequence", "zone_id", "zone_name", "priority", "start_time", "end_time",
      "duration_hours", "allocated_volume_m3", "requested_volume_m3", "unallocated_volume_m3"
    ];
    const quote = (value) => '"' + String(value ?? "").replaceAll('"', '""') + '"';
    const lines = [columns.join(",")];
    latestPlan.schedule.forEach((task) => {
      lines.push(columns.map((column) => quote(task[column])).join(","));
    });
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "prime-irrigation-schedule.csv";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  addZoneButton.addEventListener("click", () => createZoneCard({
    zone_name: "New field zone", crop_name: "Wheat", crop_stage: "mid_season", priority: 3,
    area_ha: 1, eto_mm_day: 5, crop_coefficient: 1.15, root_depth_m: 0.5,
    available_water_mm_m: 120, current_depletion_pct: 55,
    allowable_depletion_pct: 50, efficiency_pct: 85, effective_rain_mm: 0
  }));
  zoneList.addEventListener("click", (event) => {
    const remove = event.target.closest("[data-remove-zone]");
    if (remove && zoneList.children.length > 1) {
      remove.closest(".zone-card").remove();
      updateZoneControls();
    }
  });
  zoneList.addEventListener("change", (event) => {
    const field = event.target;
    if (field.matches('[data-field="crop_name"]')) {
      const option = field.selectedOptions[0];
      const coefficient = field.closest(".zone-card").querySelector('[data-field="crop_coefficient"]');
      if (option.dataset.kc) coefficient.value = option.dataset.kc;
    }
    if (field.matches('[data-field="stage_change_day"]')) syncStageControls(field.closest(".zone-card"));
  });
  zonePlanForm.addEventListener("submit", generatePlan);
  exportPlanButton.addEventListener("click", exportPlanCsv);
  [
    { zone_name: "North field", crop_name: "Wheat", crop_stage: "mid_season", priority: 4, area_ha: 1.2, eto_mm_day: 5.2, crop_coefficient: 1.15, root_depth_m: 0.6, available_water_mm_m: 140, current_depletion_pct: 58, allowable_depletion_pct: 50, efficiency_pct: 85, effective_rain_mm: 0 },
    { zone_name: "South field", crop_name: "Maize", crop_stage: "development", priority: 5, area_ha: 0.8, eto_mm_day: 5.4, crop_coefficient: 1.2, root_depth_m: 0.55, available_water_mm_m: 125, current_depletion_pct: 64, allowable_depletion_pct: 50, efficiency_pct: 88, effective_rain_mm: 0 },
    { zone_name: "Orchard block", crop_name: "Vegetables", crop_stage: "mid_season", priority: 2, area_ha: 1.4, eto_mm_day: 4.8, crop_coefficient: 1.05, root_depth_m: 0.7, available_water_mm_m: 135, current_depletion_pct: 38, allowable_depletion_pct: 50, efficiency_pct: 82, effective_rain_mm: 1 }
  ].forEach(createZoneCard);

  cropSelect.addEventListener("change", () => {
    const selected = cropSelect.selectedOptions[0];
    if (selected && selected.dataset.kc) form.elements.crop_coefficient.value = selected.dataset.kc;
  });
  form.addEventListener("submit", calculate);
  form.addEventListener("reset", () => {
    window.setTimeout(() => { clearError(); calculate(); }, 0);
  });
  checkHealth().then((online) => { if (online) calculate(); });
})();
