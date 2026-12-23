"use strict";

const $ = (id) => document.getElementById(id);
let activeRun = null;
let selectedDevice = null;

function el(tag, className = "", text = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== null && text !== undefined) node.textContent = String(text);
  return node;
}

function dateText(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function stateKind(status) {
  if (status === "PASS") return "good";
  if (status === "FAIL") return "bad";
  if (status === "MANUAL_REVIEW") return "warn";
  return "muted";
}

function badge(status) {
  return el("span", `state state-${stateKind(status)}`, status || "UNKNOWN");
}

function statusOf(run) {
  const counts = run.summary || {};
  if (counts.FAIL > 0) return "FAIL";
  if (counts.MANUAL_REVIEW > 0) return "MANUAL_REVIEW";
  return "PASS";
}

function renderDeviceGrid(run) {
  const grid = $("security-audit-device-grid");
  grid.replaceChildren();
  for (const device of run.devices || []) {
    const card = el("button", `security-device-card ${selectedDevice === device.device ? "selected" : ""}`);
    card.type = "button";
    card.addEventListener("click", () => selectDevice(device.device));
    const top = el("div", "security-device-card-top");
    top.append(el("strong", "", device.device));
    top.append(badge(device.overall_status));
    card.append(top);

    const countRow = el("div", "security-device-card-counts");
    for (const [label, key] of [
      ["Pass", "PASS"], ["Fail", "FAIL"], ["Review", "MANUAL_REVIEW"],
    ]) {
      const item = el("span");
      item.append(el("strong", "", device.counts?.[key] ?? 0));
      item.append(el("small", "", label));
      countRow.append(item);
    }
    card.append(countRow);
    card.append(el("small", "security-device-card-date", dateText(device.audited_at)));
    grid.append(card);
  }
  if (!run.devices?.length) grid.append(el("p", "empty-note", "No device reports were included."));
}

function renderChecks() {
  const body = $("security-audit-checks");
  body.replaceChildren();
  if (!activeRun || !selectedDevice) {
    const row = el("tr");
    const cell = el("td", "empty-cell", "Select a device above to view its security checks.");
    cell.colSpan = 3;
    row.append(cell);
    body.append(row);
    return;
  }

  const device = activeRun.devices.find(item => item.device === selectedDevice);
  if (!device) return;
  const filter = $("security-audit-filter").value;
  const checks = (device.checks || []).filter(item => filter === "all" || item.status === filter);

  if (!checks.length) {
    const row = el("tr");
    const cell = el("td", "empty-cell", "No checks match this filter.");
    cell.colSpan = 3;
    row.append(cell);
    body.append(row);
    return;
  }

  for (const check of checks) {
    const row = el("tr");
    row.append(el("td", "mono-cell", check.rule));
    const statusCell = el("td");
    statusCell.append(badge(check.status));
    row.append(statusCell);
    row.append(el("td", "security-check-detail", check.detail));
    body.append(row);
  }
}

function selectDevice(deviceId) {
  selectedDevice = deviceId;
  const device = activeRun?.devices.find(item => item.device === deviceId);
  $("security-findings-title").textContent = device ? `${device.device} security findings` : "Select a device";
  $("security-findings-subtitle").textContent =
    device ? `${device.audit_type} · Audited ${dateText(device.audited_at)}` : "Choose an audited device above.";
  renderDeviceGrid(activeRun);
  renderChecks();
}

function renderRun(run) {
  activeRun = run || null;
  selectedDevice = null;
  if (!run) {
    for (const id of ["security-audit-devices", "security-audit-pass", "security-audit-fail", "security-audit-review"]) {
      $(id).textContent = "—";
    }
    $("security-audit-run-title").textContent = "No security audit report found";
    $("security-audit-run-meta").textContent = "Run a Backup operation to collect configurations and generate a security audit.";
    $("security-audit-run-state").textContent = "NOT RUN";
    $("security-audit-run-state").className = "state state-muted";
    $("security-audit-device-grid").replaceChildren(el("p", "empty-note", "Security audit results will appear here after a backup run."));
    $("security-findings-title").textContent = "Select a device";
    $("security-findings-subtitle").textContent = "No report is currently available.";
    renderChecks();
    return;
  }

  const counts = run.summary || {};
  $("security-audit-devices").textContent = run.device_count ?? 0;
  $("security-audit-pass").textContent = counts.PASS ?? 0;
  $("security-audit-fail").textContent = counts.FAIL ?? 0;
  $("security-audit-review").textContent = counts.MANUAL_REVIEW ?? 0;
  $("security-audit-run-title").textContent = `Security audit · ${run.device_count} device(s)`;
  $("security-audit-run-meta").textContent =
    `${run.report_file} · Generated ${dateText(run.generated_at)}`;
  const overall = statusOf(run);
  $("security-audit-run-state").textContent = overall;
  $("security-audit-run-state").className = `state state-${stateKind(overall)}`;
  $("security-audit-updated").textContent = `Last update: ${dateText(run.generated_at)}`;
  renderDeviceGrid(run);
  if (run.devices?.length) selectDevice(run.devices[0].device);
}

async function readJson(response) {
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || `Request failed: HTTP ${response.status}`);
  return data;
}

async function loadLatest() {
  const response = await fetch("/api/security-audit", { cache: "no-store" });
  const data = await readJson(response);
  renderRun(data.available ? data.report : null);
  $("security-audit-status").textContent = data.available ? "Latest audit loaded" : "No audit reports";
}

async function openHistoricalRun(runId) {
  const response = await fetch("/api/security-audit/history?limit=100", { cache: "no-store" });
  const data = await readJson(response);
  const run = (data.runs || []).find(item => item.run_id === runId);
  if (!run) throw new Error("Audit run not found in history.");
  renderRun(run);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadHistory() {
  const body = $("security-audit-history");
  body.replaceChildren();
  try {
    const response = await fetch("/api/security-audit/history?limit=30", { cache: "no-store" });
    const data = await readJson(response);
    for (const run of data.runs || []) {
      const row = el("tr");
      row.append(el("td", "mono-cell", run.run_id));
      row.append(el("td", "date-cell", dateText(run.generated_at)));
      row.append(el("td", "", run.device_count));
      row.append(el("td", "", run.summary?.PASS ?? 0));
      row.append(el("td", "", run.summary?.FAIL ?? 0));
      row.append(el("td", "", run.summary?.MANUAL_REVIEW ?? 0));
      const actionCell = el("td");
      const button = el("button", "button button-secondary button-small", "Open");
      button.type = "button";
      button.addEventListener("click", async () => {
        try {
          await openHistoricalRun(run.run_id);
          $("security-audit-status").textContent = "Historical audit loaded";
        } catch (error) {
          $("security-audit-status").textContent = error.message;
        }
      });
      actionCell.append(button);
      row.append(actionCell);
      body.append(row);
    }
    if (!data.runs?.length) {
      const row = el("tr");
      const cell = el("td", "empty-cell", "No security audit runs found.");
      cell.colSpan = 7;
      row.append(cell);
      body.append(row);
    }
  } catch (error) {
    const row = el("tr");
    const cell = el("td", "empty-cell error-text", error.message);
    cell.colSpan = 7;
    row.append(cell);
    body.append(row);
  }
}

$("refresh-security-audit").addEventListener("click", async () => {
  try {
    await loadLatest();
    await loadHistory();
  } catch (error) {
    $("security-audit-status").textContent = error.message;
  }
});
$("refresh-security-audit-history").addEventListener("click", loadHistory);
$("security-audit-filter").addEventListener("change", renderChecks);

(async function initialize() {
  try {
    await loadLatest();
  } catch (error) {
    $("security-audit-status").textContent = error.message;
    renderRun(null);
  }
  await loadHistory();
})();
