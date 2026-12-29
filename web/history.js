(() => {
  "use strict";

  const body = document.getElementById("history-table-body");
  const status = document.getElementById("history-status");
  const filter = document.getElementById("history-type-filter");
  const refreshButton = document.getElementById("history-refresh-button");
  const details = document.getElementById("history-detail");
  const detailContent = document.getElementById("history-detail-content");
  const closeButton = document.getElementById("history-close-button");
  const numberFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });
  const dateFormat = new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short"
  });

  function addCell(row, value) {
    const cell = document.createElement("td");
    cell.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
    row.append(cell);
    return cell;
  }

  function formatCreatedAt(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "Unknown date" : dateFormat.format(date);
  }

  function renderEmpty(message) {
    const row = document.createElement("tr");
    const cell = addCell(row, message);
    cell.colSpan = 5;
    cell.className = "table-empty";
    body.replaceChildren(row);
  }

  async function refreshHistory() {
    refreshButton.disabled = true;
    status.textContent = "Loading saved runs…";
    try {
      const query = new URLSearchParams({ limit: "30" });
      if (filter.value) query.set("run_type", filter.value);
      const response = await fetch("/api/history?" + query.toString(), {
        headers: { Accept: "application/json" }
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Run history could not be loaded.");
      if (!Array.isArray(data.runs)) throw new Error("The run-history response is invalid.");

      body.replaceChildren();
      if (data.runs.length === 0) {
        renderEmpty("No saved calculations match this filter.");
      } else {
        data.runs.forEach((record) => {
          const row = document.createElement("tr");
          addCell(row, formatCreatedAt(record.created_at));
          addCell(row, String(record.run_type || "").replaceAll("_", " "));
          addCell(row, String(record.status || "—").replaceAll("_", " "));
          const volume = typeof record.volume_m3 === "number" && Number.isFinite(record.volume_m3)
            ? numberFormat.format(record.volume_m3) + " m³" : "—";
          addCell(row, volume);
          const actionCell = document.createElement("td");
          const detailButton = document.createElement("button");
          detailButton.type = "button";
          detailButton.className = "history-view-button";
          detailButton.dataset.historyId = record.id;
          detailButton.textContent = "View";
          detailButton.setAttribute("aria-label", "View run record " + record.id);
          actionCell.append(detailButton);
          row.append(actionCell);
          body.append(row);
        });
      }
      status.textContent = data.count + " saved run" + (data.count === 1 ? "" : "s") + " loaded.";
    } catch (error) {
      renderEmpty("Run history is currently unavailable.");
      status.textContent = error instanceof Error ? error.message : "Run history could not be loaded.";
    } finally {
      refreshButton.disabled = false;
    }
  }

  async function openRecord(recordId) {
    if (!/^[0-9a-f]{32}$/.test(recordId)) return;
    status.textContent = "Loading selected run…";
    try {
      const response = await fetch("/api/history/" + recordId, {
        headers: { Accept: "application/json" }
      });
      const record = await response.json();
      if (!response.ok) throw new Error(record.error || "The run record could not be loaded.");
      detailContent.textContent = JSON.stringify(record, null, 2);
      details.hidden = false;
      status.textContent = "Run record loaded.";
    } catch (error) {
      status.textContent = error instanceof Error ? error.message : "The run record could not be loaded.";
    }
  }

  body.addEventListener("click", (event) => {
    const target = event.target instanceof Element ? event.target.closest("[data-history-id]") : null;
    if (target) void openRecord(target.dataset.historyId || "");
  });
  filter.addEventListener("change", () => void refreshHistory());
  refreshButton.addEventListener("click", () => void refreshHistory());
  closeButton.addEventListener("click", () => {
    details.hidden = true;
    detailContent.textContent = "";
  });
  window.addEventListener("prime:run-saved", () => void refreshHistory());
  void refreshHistory();
})();
