"use strict";

const byId = (id) => document.getElementById(id);
let activeReport = null;

function node(tag, className = "", value = null) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (value !== null && value !== undefined) item.textContent = String(value);
  return item;
}

function dateText(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function valueText(value) {
  if (value === undefined || value === null || value === "") return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function statusKind(status) {
  const value = String(status || "").toUpperCase();
  if (value === "PASS" || value === "COMPLETED") return "good";
  if (value === "FAIL") return "bad";
  if (["MANUAL_REVIEW", "UNKNOWN", "REVIEW REQUIRED"].includes(value)) return "warn";
  return "muted";
}

function statusBadge(status) {
  return node("span", `state state-${statusKind(status)}`, status || "UNKNOWN");
}

function setStatus(message, error = false) {
  const target = byId("assurance-status");
  target.textContent = message;
  target.classList.toggle("error-text", error);
}

function reportOverall(counts) {
  if (Number(counts.FAIL || 0) > 0) return "FAIL";
  if (Number(counts.MANUAL_REVIEW || 0) > 0 || Number(counts.UNKNOWN || 0) > 0) return "REVIEW REQUIRED";
  return "PASS";
}

function renderFindings() {
  const body = byId("assurance-results");
  body.replaceChildren();
  if (!activeReport) {
    const row = node("tr");
    const cell = node("td", "empty-cell", "No validation report yet. Run validation to generate the first result set.");
    cell.colSpan = 7;
    row.append(cell);
    body.append(row);
    return;
  }

  const query = byId("assurance-device-filter").value.trim().toLowerCase();
  const filter = byId("assurance-status-filter").value;
  const results = activeReport.results || [];
  const visible = results.filter(result => {
    const matchesQuery = [result.device, result.interface, result.rule]
      .filter(Boolean)
      .some(value => String(value).toLowerCase().includes(query));
    return matchesQuery && (filter === "all" || result.status === filter);
  });

  byId("assurance-result-count").textContent = `${visible.length} of ${results.length} findings`;
  if (!visible.length) {
    const row = node("tr");
    const cell = node("td", "empty-cell", "No findings match the selected filters.");
    cell.colSpan = 7;
    row.append(cell);
    body.append(row);
    return;
  }

  for (const result of visible) {
    const row = node("tr");
    row.append(node("td", "mono-cell", result.rule));
    row.append(node("td", "primary-cell", result.device));
    row.append(node("td", "", result.interface || "Device"));
    const status = node("td");
    status.append(statusBadge(result.status));
    row.append(status);

    const expected = result.expected_mode ??
      result.expected_vlans ??
      result.expected_native_vlan;
    const observed = result.observed_mode ??
      result.observed_vlans ??
      result.observed_native_vlan;

    row.append(node("td", "value-cell", valueText(expected)));
    row.append(node("td", "value-cell", valueText(observed)));
    row.append(node("td", "detail-cell", result.detail || "No additional detail"));
    body.append(row);
  }
}

function renderReport(report) {
  activeReport = report || null;
  const zeroCounts = { PASS: 0, FAIL: 0, MANUAL_REVIEW: 0, UNKNOWN: 0 };
  if (!report) {
    for (const [id, value] of [
      ["assurance-total", "—"], ["assurance-pass", "—"],
      ["assurance-fail", "—"], ["assurance-review", "—"],
      ["assurance-unknown", "—"],
    ]) byId(id).textContent = value;
    byId("assurance-report-heading").textContent = "No report generated";
    byId("assurance-report-meta").textContent = "Run validation to create a report from the latest saved configurations.";
    byId("assurance-report-state").className = "state state-muted";
    byId("assurance-report-state").textContent = "NOT RUN";
    byId("assurance-evidence").textContent =
      "No report is available. Validation reads saved snapshots from private Local Git and compares them with Network Intent.";
    byId("assurance-updated").textContent = "Last update: not recorded";
    renderFindings();
    return;
  }

  const counts = report.counts || zeroCounts;
  const results = report.results || [];
  const total = report.total_checks ?? results.length;
  byId("assurance-total").textContent = total;
  byId("assurance-pass").textContent = counts.PASS ?? 0;
  byId("assurance-fail").textContent = counts.FAIL ?? 0;
  byId("assurance-review").textContent = counts.MANUAL_REVIEW ?? 0;
  byId("assurance-unknown").textContent = counts.UNKNOWN ?? 0;

  const overall = reportOverall(counts);
  byId("assurance-report-heading").textContent = overall === "PASS"
    ? "Validation completed — no failed checks"
    : overall === "FAIL"
      ? "Validation completed — failures detected"
      : "Validation completed — review required";
  byId("assurance-report-meta").textContent =
    `${report.report_id || "Saved report"} · Generated ${dateText(report.generated_at)}`;
  byId("assurance-report-state").className = `state state-${statusKind(overall)}`;
  byId("assurance-report-state").textContent = overall;

  const source = report.source || {};
  const devices = report.device_sources || {};
  const deviceSummary = Object.entries(devices).map(([id, item]) =>
    `${id} (${String(item.blob_id || "no snapshot").slice(0, 12)})`
  ).join(" · ");
  byId("assurance-evidence").textContent =
    `Source: ${source.type || "Private Local Git"} · Revision: ${source.revision || "Unavailable"} · ` +
    `Interfaces checked: ${report.interfaces_checked ?? "—"} · Devices: ${deviceSummary || "Unavailable"}`;
  byId("assurance-updated").textContent = `Last update: ${dateText(report.generated_at)}`;
  renderFindings();
}

async function readJson(response) {
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`Server returned HTTP ${response.status} without valid JSON.`);
  }
  if (!response.ok) throw new Error(payload.detail || `Request failed: HTTP ${response.status}`);
  return payload;
}

async function loadLatest() {
  const response = await fetch("/api/assurance", { cache: "no-store" });
  const data = await readJson(response);
  if (data.available && data.report) {
    renderReport(data.report);
    setStatus("Latest report loaded");
  } else {
    renderReport(null);
    setStatus("No validation report");
  }
}

async function runValidation() {
  const button = byId("run-validation");
  button.disabled = true;
  button.textContent = "Validating…";
  setStatus("Reading saved snapshots from Local Git…");
  try {
    const response = await fetch("/api/assurance/run", {
      method: "POST",
      cache: "no-store",
    });
    const report = await readJson(response);
    renderReport(report);
    setStatus("Validation completed");
    await loadHistory();
  } catch (error) {
    setStatus(`Validation failed: ${error.message}`, true);
  } finally {
    button.disabled = false;
    button.textContent = "Run validation";
  }
}

async function openReport(reportId) {
  setStatus(`Loading report ${reportId}…`);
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
  body.replaceChildren();
  try {
    const response = await fetch("/api/assurance/history?limit=30", { cache: "no-store" });
    const data = await readJson(response);

    for (const report of data.reports || []) {
      const row = node("tr");
      row.append(node("td", "mono-cell", report.report_id));
      row.append(node("td", "date-cell", dateText(report.generated_at)));
      row.append(node("td", "mono-cell revision-cell", report.git_revision || "—"));
      row.append(node("td", "", report.total_checks ?? 0));
      const statusCell = node("td");
      // Status is derived from the result counts included in the history summary.
      const counts = report.counts || {};
      statusCell.append(statusBadge(reportOverall(counts)));
      row.append(statusCell);
      const actionCell = node("td");
      const button = node("button", "button button-secondary button-small", "Open report");
      button.type = "button";
      button.addEventListener("click", () => openReport(report.report_id));
      actionCell.append(button);
      row.append(actionCell);
      body.append(row);
    }

    if (!data.reports?.length) {
      const row = node("tr");
      const cell = node("td", "empty-cell", "No validation reports found.");
      cell.colSpan = 6;
      row.append(cell);
      body.append(row);
    }
  } catch (error) {
    const row = node("tr");
    const cell = node("td", "empty-cell error-text", error.message);
    cell.colSpan = 6;
    row.append(cell);
    body.append(row);
  }
}

byId("run-validation").addEventListener("click", runValidation);
byId("refresh-assurance").addEventListener("click", async () => {
  try { await loadLatest(); await loadHistory(); }
  catch (error) { setStatus(`Refresh failed: ${error.message}`, true); }
});
byId("refresh-assurance-history").addEventListener("click", loadHistory);
byId("assurance-device-filter").addEventListener("input", renderFindings);
byId("assurance-status-filter").addEventListener("change", renderFindings);

(async function initialize() {
  try {
    await loadLatest();
  } catch (error) {
    setStatus(`Unable to load latest report: ${error.message}`, true);
    renderReport(null);
  }
  await loadHistory();
})();
