"use strict";

const byId = (id) => document.getElementById(id);

function node(tag, className, value) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (value !== undefined && value !== null) item.textContent = String(value);
  return item;
}

function dateText(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function valueText(value) {
  if (value === undefined || value === null) return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function statusBadge(status) {
  const badge = node("span", "assurance-status-badge", status || "UNKNOWN");
  badge.classList.add(String(status || "unknown").toLowerCase());
  return badge;
}

function setStatus(message, error = false) {
  const status = byId("assurance-status");
  status.textContent = message;
  status.classList.toggle("error", error);
}

function renderReport(report) {
  if (!report) {
    byId("assurance-report-meta").textContent = "No validation report available.";
    byId("assurance-report-state").textContent = "NO DATA";
    byId("assurance-results").replaceChildren(
      node("tr", "", "")
    );
    return;
  }

  const counts = report.counts || {};
  const total = report.total_checks ?? report.results?.length ?? 0;

  byId("assurance-total").textContent = total;
  byId("assurance-pass").textContent = counts.PASS ?? 0;
  byId("assurance-fail").textContent = counts.FAIL ?? 0;
  byId("assurance-review").textContent = counts.MANUAL_REVIEW ?? 0;
  byId("assurance-unknown").textContent = counts.UNKNOWN ?? 0;

  byId("assurance-report-meta").textContent =
    `${report.report_id} · Generated ${dateText(report.generated_at)}`;

  const hasFailures = Number(counts.FAIL || 0) > 0;
  const needsReview =
    Number(counts.MANUAL_REVIEW || 0) > 0 ||
    Number(counts.UNKNOWN || 0) > 0;

  const overall = hasFailures ? "FAIL" : needsReview ? "REVIEW REQUIRED" : "PASS";
  byId("assurance-report-state").textContent = overall;
  byId("assurance-report-state").className =
    `assurance-tag ${hasFailures ? "danger" : needsReview ? "warning" : "success"}`;

  const source = report.source || {};
  const revision = source.revision || "Unavailable";
  const devices = report.device_sources || {};
  const deviceSummary = Object.entries(devices).map(([id, item]) => {
    return `${id}: ${item.blob_id || "no blob"}`;
  }).join(" · ");

  byId("assurance-evidence").textContent =
    `Source: ${source.type || "Unknown"} · Git revision: ${revision} · ` +
    `Interfaces checked: ${report.interfaces_checked ?? "—"} · ` +
    `Device evidence: ${deviceSummary || "Unavailable"}`;

  const body = byId("assurance-results");
  body.replaceChildren();

  const results = report.results || [];
  byId("assurance-result-count").textContent = `${results.length} RESULTS`;

  if (!results.length) {
    const row = node("tr");
    const cell = node("td", "assurance-empty", "No results in this report.");
    cell.colSpan = 7;
    row.append(cell);
    body.append(row);
    return;
  }

  for (const result of results) {
    const row = node("tr");
    row.append(node("td", "rule-cell", result.rule));
    row.append(node("td", "", result.device));
    row.append(node("td", "", result.interface));
    const statusCell = node("td");
    statusCell.append(statusBadge(result.status));
    row.append(statusCell);

    const expected = result.expected_mode ??
      result.expected_vlans ??
      result.expected_native_vlan;

    const observed = result.observed_mode ??
      result.observed_vlans ??
      result.observed_native_vlan;

    row.append(node("td", "value-cell", valueText(expected)));
    row.append(node("td", "value-cell", valueText(observed)));
    row.append(node("td", "detail-cell", result.detail || "No detail"));
    body.append(row);
  }
}

async function readJson(response) {
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`Server returned HTTP ${response.status} without valid JSON.`);
  }
  if (!response.ok) {
    throw new Error(payload.detail || `Request failed: HTTP ${response.status}`);
  }
  return payload;
}

async function loadLatest() {
  const response = await fetch("/api/assurance", { cache: "no-store" });
  const data = await readJson(response);

  if (data.available && data.report) {
    renderReport(data.report);
    setStatus("Latest saved report loaded");
  } else {
    renderReport(null);
    setStatus("No validation report available");
  }
}

async function runValidation() {
  const button = byId("run-validation");
  button.disabled = true;
  button.textContent = "Running validation...";
  setStatus("Reading latest Ansible-managed snapshots from private local Git...");

  try {
    const response = await fetch("/api/assurance/run", {
      method: "POST",
      cache: "no-store",
    });

    const report = await readJson(response);
    renderReport(report);
    setStatus("Validation completed successfully");
    byId("assurance-updated").textContent =
      `Updated: ${dateText(report.generated_at)}`;
    await loadHistory();
  } catch (error) {
    setStatus(`Validation failed: ${error.message}`, true);
  } finally {
    button.disabled = false;
    button.textContent = "Run Validation";
  }
}

async function openReport(reportId) {
  setStatus(`Loading report ${reportId}...`);

  try {
    const response = await fetch(
      `/api/assurance/reports/${encodeURIComponent(reportId)}`,
      { cache: "no-store" }
    );
    const report = await readJson(response);
    renderReport(report);
    setStatus("Historical report loaded");
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (error) {
    setStatus(`Unable to load report: ${error.message}`, true);
  }
}

async function loadHistory() {
  const body = byId("assurance-history");
  body.replaceChildren(node("tr", "", ""));

  try {
    const response = await fetch("/api/assurance/history?limit=30", {
      cache: "no-store",
    });
    const data = await readJson(response);
    body.replaceChildren();

    for (const report of data.reports || []) {
      const row = node("tr");
      row.append(node("td", "report-name", report.report_id));
      row.append(node("td", "", dateText(report.generated_at)));
      row.append(node("td", "revision-cell", report.git_revision || "—"));
      row.append(node("td", "", report.total_checks));

      const actionCell = node("td");
      const button = node("button", "history-open", "View");
      button.type = "button";
      button.addEventListener("click", () => openReport(report.report_id));
      actionCell.append(button);
      row.append(actionCell);
      body.append(row);
    }

    if (!data.reports?.length) {
      const row = node("tr");
      const cell = node("td", "assurance-empty", "No reports found.");
      cell.colSpan = 5;
      row.append(cell);
      body.append(row);
    }
  } catch (error) {
    const row = node("tr");
    const cell = node("td", "assurance-error", error.message);
    cell.colSpan = 5;
    row.append(cell);
    body.replaceChildren(row);
  }
}

byId("run-validation").addEventListener("click", runValidation);
byId("refresh-assurance-history").addEventListener("click", loadHistory);

(async function initialize() {
  try {
    await loadLatest();
  } catch (error) {
    setStatus(`Unable to load latest report: ${error.message}`, true);
  }
  await loadHistory();
})();
