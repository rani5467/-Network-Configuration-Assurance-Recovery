"use strict";

const $ = (id) => document.getElementById(id);
let backupDevices = [];
let selectedDevice = null;
let selectedHistory = [];
let activeRunId = null;
let runPollCancelled = false;

function makeElement(tag, className = "", value = null) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== null && value !== undefined) node.textContent = String(value);
  return node;
}

function formatDate(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

function stateKind(value) {
  const status = String(value || "").toUpperCase();
  if (["SUCCESS", "FRESH", "COMPLETED"].includes(status)) return "good";
  if (["STALE", "PENDING", "RUNNING", "INTERRUPTED"].includes(status)) return "warn";
  if (["MISSING", "FAILED", "FAILED_LAST_ATTEMPT", "HISTORY_ERROR"].includes(status)) return "bad";
  return "muted";
}

function badge(value, label = value) {
  return makeElement("span", `state state-${stateKind(value)}`, label || "Unknown");
}

function backupDisplay(device) {
  if (device.backup_status === "SUCCESS" && device.freshness?.status === "STALE") return "STALE";
  return device.backup_status || "UNKNOWN";
}

function setStatus(message, error = false) {
  const status = $("backup-data-status");
  status.textContent = message;
  status.classList.toggle("error-text", error);
}

function renderInventory(data) {
  const summary = data.summary || {};
  backupDevices = data.devices || [];
  $("backup-managed").textContent = summary.managed_devices ?? backupDevices.length;
  $("backup-available").textContent = summary.backups_available ?? "—";
  $("backup-missing").textContent = summary.backups_missing ?? "—";
  $("backup-versions").textContent = backupDevices.reduce(
    (total, device) => total + Number(device.version_count || 0), 0
  );

  const body = $("backup-device-rows");
  body.replaceChildren();
  const query = $("backup-search").value.trim().toLowerCase();
  const filter = $("backup-filter").value;

  const visible = backupDevices.filter(device => {
    const matchesQuery = [device.device_id, device.inventory_hostname]
      .filter(Boolean)
      .some(value => String(value).toLowerCase().includes(query));
    const status = backupDisplay(device);
    const matchesFilter =
      filter === "all" ||
      (filter === "fresh" && status === "SUCCESS" && device.freshness?.status === "FRESH") ||
      (filter === "stale" && device.freshness?.status === "STALE") ||
      (filter === "missing" && status === "MISSING") ||
      (filter === "failed" && ["FAILED_LAST_ATTEMPT", "HISTORY_ERROR"].includes(status));
    return matchesQuery && matchesFilter;
  });

  if (!visible.length) {
    const tr = makeElement("tr");
    const cell = makeElement("td", "empty-cell", "No devices match this filter.");
    cell.colSpan = 7;
    tr.append(cell);
    body.append(tr);
    return;
  }

  for (const device of visible) {
    const row = makeElement("tr", `backup-device-row ${selectedDevice === device.device_id ? "selected" : ""}`);
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.setAttribute("aria-label", `Show backup history for ${device.device_id}`);

    const identity = makeElement("td");
    identity.append(makeElement("strong", "primary-cell-link", device.device_id));
    identity.append(makeElement("small", "", `Ansible host: ${device.inventory_hostname || device.device_id}`));
    row.append(identity);

    const collection = makeElement("td");
    collection.append(badge(device.backup_status));
    row.append(collection);

    const freshness = makeElement("td");
    freshness.append(badge(device.freshness?.status || "UNKNOWN"));
    if (device.freshness?.age_seconds !== undefined) {
      freshness.append(makeElement("small", "", `Age: ${Math.floor(device.freshness.age_seconds / 60)} min`));
    }
    row.append(freshness);
    row.append(makeElement("td", "date-cell", formatDate(device.last_success_at)));
    row.append(makeElement("td", "mono-cell", device.version_count ?? 0));
    row.append(makeElement("td", "date-cell", formatDate(device.last_change_at)));

    const action = makeElement("td");
    const open = makeElement("a", "row-action", "History");
    open.href = `/backups?device=${encodeURIComponent(device.device_id)}`;
    action.append(open);
    row.append(action);

    const select = () => loadDeviceHistory(device.device_id);
    row.addEventListener("click", (event) => {
      if (event.target.closest("a")) event.preventDefault();
      select();
    });
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select();
      }
    });
    body.append(row);
  }
}

function renderVersionSelectors(versions) {
  for (const id of ["compare-from", "compare-to"]) {
    const select = $(id);
    select.replaceChildren(new Option(id === "compare-from" ? "Select base version" : "Select target version", ""));
    for (const version of versions) {
      select.add(new Option(`${version.short_commit} · ${formatDate(version.timestamp)}`, version.commit));
    }
    select.disabled = versions.length < 2;
  }
  if (versions.length >= 2) {
    $("compare-from").value = versions[1].commit;
    $("compare-to").value = versions[0].commit;
  }
  updateCompareButton();
}

function updateCompareButton() {
  const from = $("compare-from").value;
  const to = $("compare-to").value;
  $("compare-versions").disabled = !from || !to || from === to;
}

async function loadDeviceHistory(deviceId) {
  selectedDevice = deviceId;
  selectedHistory = [];
  document.querySelectorAll(".backup-device-row").forEach(row => {
    row.classList.toggle("selected", row.querySelector(".primary-cell-link")?.textContent === deviceId);
  });

  $("history-title").textContent = `${deviceId} configuration history`;
  $("history-subtitle").textContent = "Loading saved versions…";
  $("history-count").textContent = "Loading";
  $("history-summary").replaceChildren(makeElement("p", "empty-note", "Retrieving backup metadata…"));
  $("history-list").replaceChildren();
  $("compare-summary").hidden = true;
  $("configuration-diff").hidden = true;
  $("compare-status").textContent = "Select two saved versions to compare.";
  $("compare-from").replaceChildren(new Option("Select base version", ""));
  $("compare-to").replaceChildren(new Option("Select target version", ""));
  $("compare-from").disabled = true;
  $("compare-to").disabled = true;
  $("compare-versions").disabled = true;

  try {
    const response = await fetch(
      `/api/devices/${encodeURIComponent(deviceId)}/configuration/history`,
      { cache: "no-store" }
    );
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `History API returned HTTP ${response.status}`);
    }

    const history = await response.json();
    selectedHistory = history.versions || [];
    $("history-subtitle").textContent = `Ansible host: ${history.inventory_hostname || deviceId}`;
    $("history-count").textContent = `${history.version_count || 0} versions`;

    const summary = $("history-summary");
    summary.replaceChildren();
    const metrics = [
      ["Collection", history.backup_status],
      ["Freshness", history.freshness?.status || "UNKNOWN"],
      ["Last successful backup", formatDate(history.last_success_at)],
      ["Last configuration change", formatDate(history.last_change_at)],
      ["SNMP evidence", history.snmp_evidence || "UNKNOWN"],
      ["Repository revision", history.repository_revision || "Unavailable"],
    ];
    for (const [label, value] of metrics) {
      const item = makeElement("div", "history-summary-item");
      item.append(makeElement("span", "", label));
      item.append(makeElement("strong", "", value));
      summary.append(item);
    }

    const list = $("history-list");
    list.replaceChildren();
    for (const version of selectedHistory) {
      const card = makeElement("article", "history-version");
      const heading = makeElement("div", "history-version-heading");
      heading.append(makeElement("strong", "", version.short_commit));
      heading.append(makeElement("span", "", formatDate(version.timestamp)));
      card.append(heading);
      card.append(makeElement("p", "", version.subject || "No commit message"));
      list.append(card);
    }
    if (!selectedHistory.length) list.append(makeElement("p", "empty-note", "No saved versions are available."));
    renderVersionSelectors(selectedHistory);
  } catch (error) {
    $("history-subtitle").textContent = "Unable to load history.";
    $("history-summary").replaceChildren(makeElement("p", "empty-note error-text", error.message));
    $("history-count").textContent = "Unavailable";
  }
}

async function compareSelectedVersions() {
  const from = $("compare-from").value;
  const to = $("compare-to").value;
  if (!selectedDevice || !from || !to || from === to) return;

  $("compare-versions").disabled = true;
  $("compare-status").textContent = "Comparing saved versions…";
  $("compare-summary").hidden = true;
  $("configuration-diff").hidden = true;

  try {
    const query = new URLSearchParams({ from_commit: from, to_commit: to });
    const response = await fetch(
      `/api/devices/${encodeURIComponent(selectedDevice)}/configuration/diff?${query}`,
      { cache: "no-store" }
    );
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || `Comparison API returned HTTP ${response.status}`);

    const summary = $("compare-summary");
    summary.replaceChildren();
    const metrics = [
      ["Lines added", result.summary?.added_lines ?? 0],
      ["Lines removed", result.summary?.removed_lines ?? 0],
      ["Redacted values", result.summary?.redacted_values ?? 0],
      ["Identical", result.summary?.identical ? "Yes" : "No"],
    ];
    for (const [label, value] of metrics) {
      const item = makeElement("div", "compare-metric");
      item.append(makeElement("span", "", label));
      item.append(makeElement("strong", "", value));
      summary.append(item);
    }

    $("compare-status").textContent =
      `Comparison complete · ${result.from_version.short_commit} → ${result.to_version.short_commit}`;
    $("configuration-diff").textContent = result.diff || "No differences found.";
    $("configuration-diff").hidden = false;
    summary.hidden = false;
  } catch (error) {
    $("compare-status").textContent = `Comparison failed: ${error.message}`;
  } finally {
    updateCompareButton();
  }
}

async function loadBackups() {
  setStatus("Loading backup inventory…");
  try {
    const response = await fetch("/api/configuration", { cache: "no-store" });
    if (!response.ok) throw new Error(`Backup inventory API returned HTTP ${response.status}`);
    const data = await response.json();
    renderInventory(data);
    $("backup-inventory-message").textContent =
      `${data.devices?.length || 0} Ansible-managed devices · Source: ${data.source || "Unknown"} · Freshness policy: ${data.summary?.freshness_policy_minutes ?? "—"} min`;
    $("backup-last-updated").textContent = `Updated ${formatDate(data.generated_at)}`;
    setStatus("Backup inventory loaded");

    const requested = new URLSearchParams(window.location.search).get("device");
    if (requested && backupDevices.some(item => item.device_id === requested)) {
      await loadDeviceHistory(requested);
    } else if (selectedDevice && backupDevices.some(item => item.device_id === selectedDevice)) {
      await loadDeviceHistory(selectedDevice);
    } else if (backupDevices.length) {
      await loadDeviceHistory(backupDevices[0].device_id);
    }
  } catch (error) {
    setStatus(`Backup inventory unavailable: ${error.message}`, true);
    $("backup-device-rows").replaceChildren();
    const row = makeElement("tr");
    const cell = makeElement("td", "empty-cell error-text", error.message);
    cell.colSpan = 7;
    row.append(cell);
    $("backup-device-rows").append(row);
  }
}

function populateDeviceChoices() {
  const host = $("backup-device-choices");
  host.replaceChildren();
  for (const device of backupDevices) {
    const label = makeElement("label", "check-row");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = device.device_id;
    checkbox.className = "backup-device-checkbox";
    label.append(checkbox);
    label.append(makeElement("span", "", `${device.device_id} · ${device.inventory_hostname || device.device_id}`));
    host.append(label);
  }
}

function updateDeviceChoiceVisibility() {
  const all = $("backup-all-devices").checked;
  $("backup-device-choices").hidden = all;
}

function showRunDetail(run) {
  const target = $("backup-run-detail");
  target.replaceChildren();
  const heading = makeElement("div", "run-detail-heading");
  heading.append(makeElement("strong", "", `Run ${run.run_id?.slice(0, 12) || ""}`));
  heading.append(badge(run.status));
  target.append(heading);

  if (run.error) target.append(makeElement("p", "error-text", run.error));
  if (run.result?.devices) {
    const rows = makeElement("div", "run-device-results");
    for (const [device, result] of Object.entries(run.result.devices)) {
      const item = makeElement("div", "run-device-result");
      item.append(makeElement("strong", "", device));
      item.append(badge(result.status));
      item.append(makeElement("small", "", result.configuration_changed ? "Configuration changed" : "No configuration change"));
      rows.append(item);
    }
    target.append(rows);
  }
}

async function loadBackupRuns() {
  const body = $("backup-run-rows");
  try {
    const response = await fetch("/api/backups/runs?limit=20", { cache: "no-store" });
    if (!response.ok) throw new Error(`Backup runs API returned HTTP ${response.status}`);
    const data = await response.json();
    body.replaceChildren();

    for (const run of data.runs || []) {
      const row = makeElement("tr", "run-row");
      row.tabIndex = 0;
      row.append(makeElement("td", "mono-cell", run.run_id.slice(0, 12)));
      row.append(makeElement("td", "date-cell", formatDate(run.started_at || run.created_at)));
      row.append(makeElement("td", "", run.requested_devices?.length ? run.requested_devices.join(", ") : "All managed devices"));
      const status = makeElement("td");
      status.append(badge(run.status));
      row.append(status);
      const result = run.result;
      const summary = result
        ? `${Object.values(result.devices || {}).filter(item => item.status === "SUCCESS").length} successful / ${Object.keys(result.devices || {}).length} total`
        : run.error || "Waiting for result";
      row.append(makeElement("td", "", summary));
      const open = () => {
        showRunDetail(run);
        activeRunId = run.run_id;
      };
      row.addEventListener("click", open);
      row.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          open();
        }
      });
      body.append(row);
    }
    if (!data.runs?.length) {
      const row = makeElement("tr");
      const cell = makeElement("td", "empty-cell", "No backup operations have been run from the platform yet.");
      cell.colSpan = 5;
      row.append(cell);
      body.append(row);
    }
    if (activeRunId) {
      const selected = (data.runs || []).find(item => item.run_id === activeRunId);
      if (selected) showRunDetail(selected);
    } else if (data.runs?.length) {
      showRunDetail(data.runs[0]);
      activeRunId = data.runs[0].run_id;
    }
  } catch (error) {
    const row = makeElement("tr");
    const cell = makeElement("td", "empty-cell error-text", error.message);
    cell.colSpan = 5;
    row.replaceChildren(cell);
    body.replaceChildren(row);
  }
}

async function getRun(runId) {
  const response = await fetch(`/api/backups/runs/${encodeURIComponent(runId)}`, { cache: "no-store" });
  const run = await response.json();
  if (!response.ok) throw new Error(run.detail || `Run API returned HTTP ${response.status}`);
  return run;
}

async function watchBackupRun(runId) {
  runPollCancelled = false;
  $("backup-run-form-status").textContent = "Backup queued…";
  $("start-backup-run").disabled = true;
  for (let attempt = 0; attempt < 600 && !runPollCancelled; attempt += 1) {
    const run = await getRun(runId);
    $("backup-run-form-status").textContent =
      run.status === "PENDING" ? "Queued…" :
      run.status === "RUNNING" ? "Collecting configurations and updating Local Git…" :
      `Operation ${run.status.toLowerCase()}.`;
    showRunDetail(run);
    if (!["PENDING", "RUNNING"].includes(run.status)) {
      if (run.status === "COMPLETED") {
        $("backup-run-form-status").textContent = "Backup completed. Inventory has been refreshed.";
        await loadBackups();
      } else {
        $("backup-run-form-status").textContent = run.error || "Backup operation did not complete successfully.";
      }
      await loadBackupRuns();
      $("start-backup-run").disabled = false;
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 2000));
  }
  $("start-backup-run").disabled = false;
  if (!runPollCancelled) $("backup-run-form-status").textContent =
    "Still running. Close this dialog and check Backup runs for the latest state.";
  await loadBackupRuns();
}

async function startBackupRun(event) {
  event.preventDefault();
  const password = $("vault-password").value;
  if (!password) {
    $("backup-run-form-status").textContent = "Enter the Ansible Vault password.";
    return;
  }
  const allDevices = $("backup-all-devices").checked;
  const devices = allDevices
    ? []
    : Array.from(document.querySelectorAll(".backup-device-checkbox:checked")).map(item => item.value);
  if (!allDevices && !devices.length) {
    $("backup-run-form-status").textContent = "Select at least one device or choose all managed devices.";
    return;
  }

  $("start-backup-run").disabled = true;
  $("backup-run-form-status").textContent = "Submitting backup operation…";
  try {
    const response = await fetch("/api/backups/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ devices, vault_password: password }),
      cache: "no-store",
    });
    const result = await response.json();
    $("vault-password").value = "";
    if (!response.ok) throw new Error(result.detail || `Backup request returned HTTP ${response.status}`);
    activeRunId = result.run_id;
    await loadBackupRuns();
    await watchBackupRun(result.run_id);
  } catch (error) {
    $("vault-password").value = "";
    $("backup-run-form-status").textContent = error.message;
    $("start-backup-run").disabled = false;
  }
}

function openBackupDialog() {
  populateDeviceChoices();
  $("vault-password").value = "";
  $("backup-all-devices").checked = true;
  updateDeviceChoiceVisibility();
  $("backup-run-form-status").textContent = "";
  $("start-backup-run").disabled = false;
  $("backup-run-dialog").showModal();
}

$("refresh-backups").addEventListener("click", loadBackups);
$("refresh-backup-runs").addEventListener("click", loadBackupRuns);
$("compare-versions").addEventListener("click", compareSelectedVersions);
$("compare-from").addEventListener("change", updateCompareButton);
$("compare-to").addEventListener("change", updateCompareButton);
$("backup-search").addEventListener("input", () => renderInventory({
  summary: {
    managed_devices: backupDevices.length,
    backups_available: backupDevices.filter(d => d.backup_status === "SUCCESS").length,
    backups_missing: backupDevices.filter(d => d.backup_status === "MISSING").length,
  },
  devices: backupDevices,
}));
$("backup-filter").addEventListener("change", () => renderInventory({
  summary: {
    managed_devices: backupDevices.length,
    backups_available: backupDevices.filter(d => d.backup_status === "SUCCESS").length,
    backups_missing: backupDevices.filter(d => d.backup_status === "MISSING").length,
  },
  devices: backupDevices,
}));
$("open-backup-run").addEventListener("click", openBackupDialog);
$("close-backup-dialog").addEventListener("click", () => $("backup-run-dialog").close());
$("cancel-backup-run").addEventListener("click", () => $("backup-run-dialog").close());
$("backup-all-devices").addEventListener("change", updateDeviceChoiceVisibility);
$("backup-run-form").addEventListener("submit", startBackupRun);

loadBackups();
loadBackupRuns();
