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
    } catch (error) {
      showError(error instanceof Error ? error.message : "Unable to reach the irrigation engine.");
      setApiState(false);
    } finally {
      button.disabled = false;
      button.querySelector("span:first-child").textContent = "Calculate irrigation plan";
    }
  }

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
