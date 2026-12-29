(() => {
  "use strict";

  const byId = (id) => document.getElementById(id);
  const windowSelect = byId("analytics-window");
  const refreshButton = byId("analytics-refresh");
  const statusLine = byId("analytics-status");
  const updatedLine = byId("analytics-updated");
  const chart = byId("analytics-activity-chart");
  const statusMix = byId("analytics-status-mix");
  const chartCaption = byId("analytics-chart-caption");
  const numberFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });
  const dateTimeFormat = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" });
  const SVG_NS = "http://www.w3.org/2000/svg";
  let latestAnalytics = null;

  function svgElement(tag, attributes, text) {
    const element = document.createElementNS(SVG_NS, tag);
    Object.entries(attributes || {}).forEach(([key, value]) => element.setAttribute(key, String(value)));
    if (text !== undefined) element.textContent = String(text);
    return element;
  }

  function formatNumber(value) {
    return numberFormat.format(Number.isFinite(Number(value)) ? Number(value) : 0);
  }

  function renderChart(dailyActivity) {
    chart.replaceChildren();
    if (!Array.isArray(dailyActivity) || dailyActivity.length === 0) {
      chart.append(svgElement("text", { x: 450, y: 135, "text-anchor": "middle", class: "chart-empty-text" }, "No saved activity in this window"));
      chartCaption.textContent = "Save an irrigation calculation to populate this chart.";
      return;
    }

    const width = 900;
    const height = 270;
    const left = 42;
    const right = 18;
    const top = 18;
    const bottom = 48;
    const plotWidth = width - left - right;
    const plotHeight = height - top - bottom;
    const maxValue = Math.max(1, ...dailyActivity.map((day) => Number(day.total) || 0));
    const roundedMax = Math.max(2, Math.ceil(maxValue / 2) * 2);
    const series = [
      { key: "recommendation", color: "var(--analytics-recommendation)", label: "recommendations" },
      { key: "plan", color: "var(--analytics-plan)", label: "plans" },
      { key: "forecast", color: "var(--analytics-forecast)", label: "forecasts" }
    ];

    [0, 0.5, 1].forEach((fraction) => {
      const y = top + plotHeight * (1 - fraction);
      chart.append(svgElement("line", {
        x1: left, y1: y, x2: width - right, y2: y,
        class: "analytics-grid-line"
      }));
      chart.append(svgElement("text", {
        x: left - 10, y: y + 4, "text-anchor": "end", class: "analytics-axis-label"
      }, Math.round(roundedMax * fraction)));
    });

    const slotWidth = plotWidth / dailyActivity.length;
    const barWidth = Math.min(27, Math.max(5, slotWidth * 0.56));

    dailyActivity.forEach((day, index) => {
      const x = left + slotWidth * index + (slotWidth - barWidth) / 2;
      let yBottom = top + plotHeight;
      const values = series.map((item) => Number(day[item.key]) || 0);
      const tooltip = [
        day.date,
        ...series.map((item, position) => item.label + ": " + values[position]),
        "total: " + (Number(day.total) || 0)
      ].join(" · ");

      series.forEach((item, position) => {
        const count = values[position];
        if (count <= 0) return;
        const barHeight = (count / roundedMax) * plotHeight;
        yBottom -= barHeight;
        const rectangle = svgElement("rect", {
          x, y: yBottom, width: barWidth, height: Math.max(1, barHeight),
          rx: Math.min(4, barWidth / 3), fill: item.color, class: "analytics-bar"
        });
        rectangle.append(svgElement("title", {}, tooltip));
        chart.append(rectangle);
      });

      const showLabel = dailyActivity.length <= 14 || index % 2 === 0 || index === dailyActivity.length - 1;
      if (showLabel) {
        chart.append(svgElement("text", {
          x: x + barWidth / 2, y: height - 17, "text-anchor": "middle", class: "analytics-axis-label"
        }, day.label));
      }
    });

    const totalRecords = dailyActivity.reduce((sum, day) => sum + (Number(day.total) || 0), 0);
    chartCaption.textContent = totalRecords === 0
      ? "No saved calculations were recorded inside the selected date window."
      : totalRecords + " saved calculations across " + dailyActivity.length + " calendar days.";
  }

  function renderStatusMix(statuses, total) {
    statusMix.replaceChildren();
    if (!Array.isArray(statuses) || statuses.length === 0 || total === 0) {
      const empty = document.createElement("p");
      empty.className = "analytics-empty";
      empty.textContent = "No saved outcomes are available for this window.";
      statusMix.append(empty);
      return;
    }

    statuses.slice(0, 6).forEach((entry) => {
      const row = document.createElement("div");
      row.className = "analytics-status-row";
      const header = document.createElement("div");
      header.className = "analytics-status-row-head";
      const label = document.createElement("span");
      label.textContent = String(entry.status || "unknown").replaceAll("_", " ");
      const count = document.createElement("strong");
      count.textContent = formatNumber(entry.count);
      header.append(label, count);

      const track = document.createElement("div");
      track.className = "analytics-status-track";
      const fill = document.createElement("span");
      fill.className = "analytics-status-fill";
      fill.style.width = Math.max(0, Math.min(100, (Number(entry.count) / total) * 100)) + "%";
      track.append(fill);
      row.append(header, track);
      statusMix.append(row);
    });
  }

  function renderLatest(record) {
    if (!record) {
      byId("analytics-latest-title").textContent = "No calculation saved yet";
      byId("analytics-latest-meta").textContent = "Run a recommendation, plan or forecast to start your operational history.";
      return;
    }
    const typeLabels = {
      recommendation: "Recommendation",
      plan: "Daily plan",
      forecast: "Seven-day outlook"
    };
    const date = new Date(record.created_at);
    const dateText = Number.isNaN(date.getTime()) ? "Time unavailable" : dateTimeFormat.format(date);
    byId("analytics-latest-title").textContent =
      (typeLabels[record.run_type] || "Calculation") + " · " + String(record.status || "saved").replaceAll("_", " ");
    const volume = typeof record.volume_m3 === "number" && Number.isFinite(record.volume_m3)
      ? " · " + formatNumber(record.volume_m3) + " m³ estimated" : "";
    byId("analytics-latest-meta").textContent = dateText + volume + " · record " + String(record.id || "").slice(0, 8);
  }

  function renderAnalytics(data) {
    latestAnalytics = data;
    const byType = data.records_by_type || {};
    const getType = (key) => byType[key] || { count: 0, estimated_volume_m3: 0 };
    byId("analytics-total").textContent = formatNumber(data.records_in_window);
    byId("analytics-recommendations").textContent = formatNumber(getType("recommendation").count);
    byId("analytics-plans").textContent = formatNumber(getType("plan").count);
    byId("analytics-forecasts").textContent = formatNumber(getType("forecast").count);
    byId("analytics-volume-recommendation").textContent = formatNumber(getType("recommendation").estimated_volume_m3);
    byId("analytics-volume-plan").textContent = formatNumber(getType("plan").estimated_volume_m3);
    byId("analytics-volume-forecast").textContent = formatNumber(getType("forecast").estimated_volume_m3);
    renderChart(data.daily_activity);
    renderStatusMix(data.status_counts, Number(data.records_in_window) || 0);
    renderLatest(data.latest_run);

    const note = data.sample_limit_reached
      ? "Analytics use the latest 100 saved calculations. Older records may fall outside this sample."
      : "Analytics use " + data.sampled_records + " saved calculation record(s). No demonstration data is included.";
    byId("analytics-data-note").textContent = note;
    const date = new Date(data.generated_at);
    updatedLine.textContent = Number.isNaN(date.getTime()) ? "" : "Updated " + dateTimeFormat.format(date);
  }

  async function loadAnalytics(showLoading = true) {
    refreshButton.disabled = true;
    if (showLoading) statusLine.textContent = "Updating operational analytics…";
    try {
      const days = windowSelect.value;
      const response = await fetch("/api/analytics?days=" + encodeURIComponent(days), {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Analytics could not be loaded.");
      if (!Array.isArray(data.daily_activity) || !data.records_by_type) {
        throw new Error("The analytics response was incomplete.");
      }
      renderAnalytics(data);
      statusLine.textContent = data.records_in_window === 0
        ? "Connected · waiting for saved calculations"
        : "Live from persisted PRIME run history";
    } catch (error) {
      statusLine.textContent = error instanceof Error ? error.message : "Operational analytics are unavailable.";
      chart.replaceChildren(svgElement("text", {
        x: 450, y: 135, "text-anchor": "middle", class: "chart-empty-text"
      }, "Analytics unavailable"));
    } finally {
      refreshButton.disabled = false;
    }
  }

  windowSelect.addEventListener("change", () => void loadAnalytics());
  refreshButton.addEventListener("click", () => void loadAnalytics());
  window.addEventListener("prime:run-saved", () => void loadAnalytics(false));
  window.setInterval(() => void loadAnalytics(false), 60000);
  void loadAnalytics();
})();
