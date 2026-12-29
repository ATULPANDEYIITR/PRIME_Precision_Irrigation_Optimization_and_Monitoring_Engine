(() => {
  "use strict";

  const body = document.getElementById("history-table-body");
  const status = document.getElementById("history-status");
  const filter = document.getElementById("history-type-filter");
  const search = document.getElementById("history-search");
  const refreshButton = document.getElementById("history-refresh-button");
  const exportButton = document.getElementById("history-export-button");
  const pageInfo = document.getElementById("history-page-info");
  const pageSizeSelect = document.getElementById("history-page-size");
  const previousButton = document.getElementById("history-previous-page");
  const nextButton = document.getElementById("history-next-page");
  const details = document.getElementById("history-detail");
  const detailContent = document.getElementById("history-detail-content");
  const closeButton = document.getElementById("history-close-button");
  const numberFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });
  const dateFormat = new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short"
  });

  let allRecords = [];
  let filteredRecords = [];
  let currentPage = 1;
  let loading = false;
  let loadError = "";

  function addCell(row, value, className) {
    const cell = document.createElement("td");
    if (className) cell.className = className;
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

  function applySearch() {
    const term = search.value.trim().toLowerCase();
    filteredRecords = allRecords.filter((record) => {
      if (!term) return true;
      const searchable = [
        record.id, record.run_type, record.status, record.created_at
      ].join(" ").toLowerCase();
      return searchable.includes(term);
    });
    currentPage = 1;
    renderPage();
  }

  function renderPage() {
    const pageSize = Number.parseInt(pageSizeSelect.value, 10) || 20;
    const pageCount = Math.max(1, Math.ceil(filteredRecords.length / pageSize));
    currentPage = Math.max(1, Math.min(currentPage, pageCount));
    const startIndex = (currentPage - 1) * pageSize;
    const pageRecords = filteredRecords.slice(startIndex, startIndex + pageSize);

    body.replaceChildren();
    if (pageRecords.length === 0) {
      renderEmpty(allRecords.length === 0
        ? "No saved calculations match this filter."
        : "No records match your search.");
    } else {
      pageRecords.forEach((record) => {
        const row = document.createElement("tr");
        addCell(row, formatCreatedAt(record.created_at));
        addCell(row, String(record.run_type || "").replaceAll("_", " "), "history-type-cell");
        addCell(row, String(record.status || "—").replaceAll("_", " "), "history-status-cell");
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

    const first = filteredRecords.length === 0 ? 0 : startIndex + 1;
    const last = Math.min(startIndex + pageSize, filteredRecords.length);
    pageInfo.textContent = "Showing " + first + "–" + last + " of " + filteredRecords.length;
    previousButton.disabled = currentPage <= 1 || loading;
    nextButton.disabled = currentPage >= pageCount || loading;
    exportButton.disabled = filteredRecords.length === 0 || loading;
    status.textContent = loadError || (allRecords.length === 100
      ? "Loaded the latest 100 saved records. Search and export apply to this sample."
      : allRecords.length + " saved run" + (allRecords.length === 1 ? "" : "s") + " available in the selected filter.");
  }

  async function refreshHistory() {
    loading = true;
    refreshButton.disabled = true;
    exportButton.disabled = true;
    previousButton.disabled = true;
    nextButton.disabled = true;
    status.textContent = "Loading saved runs…";
    loadError = "";
    try {
      const query = new URLSearchParams({ limit: "100" });
      if (filter.value) query.set("run_type", filter.value);
      const response = await fetch("/api/history?" + query.toString(), {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Run history could not be loaded.");
      if (!Array.isArray(data.runs)) throw new Error("The run-history response is invalid.");
      allRecords = data.runs;
      currentPage = 1;
      applySearch();
    } catch (error) {
      allRecords = [];
      filteredRecords = [];
      renderEmpty("Run history is currently unavailable.");
      pageInfo.textContent = "No records loaded";
      loadError = error instanceof Error ? error.message : "Run history could not be loaded.";
    } finally {
      loading = false;
      refreshButton.disabled = false;
      renderPage();
    }
  }

  function csvSafe(value) {
    let text = value === null || value === undefined ? "" : String(value);
    if (/^[\s]*[=+\-@]/.test(text)) text = "'" + text;
    return '"' + text.replaceAll('"', '""') + '"';
  }

  function exportHistoryCsv() {
    if (filteredRecords.length === 0) return;
    const columns = [
      ["created_at", "Created at"],
      ["run_type", "Run type"],
      ["status", "Outcome"],
      ["volume_m3", "Estimated volume (m3)"],
      ["id", "Record ID"]
    ];
    const lines = [
      columns.map((column) => csvSafe(column[1])).join(","),
      ...filteredRecords.map((record) => columns.map(([key]) => csvSafe(record[key])).join(","))
    ];
    const blob = new Blob(["\uFEFF", lines.join("\r\n")], {
      type: "text/csv;charset=utf-8"
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "prime-run-history.csv";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function openRecord(recordId) {
    if (!/^[0-9a-f]{32}$/.test(recordId)) return;
    status.textContent = "Loading selected run…";
    try {
      const response = await fetch("/api/history/" + recordId, {
        headers: { Accept: "application/json" },
        cache: "no-store"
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
  search.addEventListener("input", applySearch);
  pageSizeSelect.addEventListener("change", () => {
    currentPage = 1;
    renderPage();
  });
  previousButton.addEventListener("click", () => {
    currentPage = Math.max(1, currentPage - 1);
    renderPage();
  });
  nextButton.addEventListener("click", () => {
    currentPage += 1;
    renderPage();
  });
  refreshButton.addEventListener("click", () => void refreshHistory());
  exportButton.addEventListener("click", exportHistoryCsv);
  closeButton.addEventListener("click", () => {
    details.hidden = true;
    detailContent.textContent = "";
  });
  window.addEventListener("prime:run-saved", () => void refreshHistory());
  void refreshHistory();
})();
