"use strict";

const $ = (id) => document.getElementById(id);

let backupDevices = [];
let selectedDevice = null;
let selectedHistory = [];

function makeElement(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== undefined && value !== null) {
    node.textContent = String(value);
  }
  return node;
}

function formatDate(value) {
  if (!value) return "Not recorded";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString();
}

function makeStatus(value) {
  const node = makeElement("span", "backup-status", value || "UNKNOWN");
  const normalized = String(value || "").toUpperCase();

  if (normalized === "SUCCESS") node.classList.add("available");
  else if (normalized === "MISSING" || normalized === "FAILED_LAST_ATTEMPT" || normalized === "HISTORY_ERROR") node.classList.add("missing");
  else if (normalized === "STALE") node.classList.add("missing");
  else node.classList.add("unknown");

  return node;
}

function setStatus(message, isError = false) {
  const node = $("backup-data-status");
  node.textContent = message;
  node.classList.toggle("is-error", isError);
}

function renderInventory(data) {
  const summary = data.summary || {};
  const devices = data.devices || [];
  backupDevices = devices;

  $("backup-managed").textContent = summary.managed_devices ?? devices.length;
  $("backup-available").textContent = summary.backups_available ?? "—";
  $("backup-missing").textContent = summary.backups_missing ?? "—";
  $("backup-versions").textContent = devices.reduce(
    (total, device) => total + Number(device.version_count || 0), 0
  );

  const body = $("backup-device-rows");
  body.replaceChildren();

  if (!devices.length) {
    body.append(makeElement("tr", "", ""));
    body.firstChild.append(
      makeElement("td", "backup-empty", "No managed devices were returned.")
    );
    body.firstChild.firstChild.colSpan = 5;
    return;
  }

  for (const device of devices) {
    const row = makeElement("tr", "backup-device-row");
    row.tabIndex = 0;
    row.setAttribute("role", "button");
    row.setAttribute("aria-label", `Show backup history for ${device.device_id}`);

    row.append(makeElement("td", "device-cell", device.device_id));
    row.append(makeElement("td", "", device.inventory_hostname || device.device_id));
    const statusCell = makeElement("td");
    const displayStatus = device.backup_status === "SUCCESS" && device.freshness?.status === "STALE"
      ? "STALE"
      : device.backup_status;
    statusCell.append(makeStatus(displayStatus));
    row.append(statusCell);
    row.append(makeElement("td", "", device.version_count ?? 0));

    const latest = device.latest_version;
    const latestText = device.last_change_at
      ? `${formatDate(device.last_change_at)} · ${latest?.subject || "Configuration changed"}`
      : latest ? `${formatDate(latest.timestamp)} · ${latest.subject || "Update"}` : "No recorded change";
    row.append(makeElement("td", "latest-change-cell", latestText));

    const selectDevice = () => loadDeviceHistory(device.device_id);
    row.addEventListener("click", selectDevice);
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectDevice();
      }
    });

    if (selectedDevice === device.device_id) row.classList.add("selected");
    body.append(row);
  }
}

function renderVersionSelectors(versions) {
  for (const id of ["compare-from", "compare-to"]) {
    const select = $(id);
    select.replaceChildren(
      new Option(id === "compare-from" ? "Select base version" : "Select target version", "")
    );

    for (const version of versions) {
      const label = `${version.short_commit} · ${formatDate(version.timestamp)}`;
      select.add(new Option(label, version.commit));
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

  document.querySelectorAll(".backup-device-row").forEach((row) => {
    row.classList.toggle(
      "selected",
      row.querySelector(".device-cell")?.textContent === deviceId
    );
  });

  $("history-title").textContent = `${deviceId} configuration history`;
  $("history-subtitle").textContent = "Loading version history...";
  $("history-count").textContent = "Loading";
  $("history-summary").replaceChildren(
    makeElement("p", "backup-empty", "Retrieving local Git configuration history...")
  );
  $("history-list").replaceChildren();
  $("compare-summary").hidden = true;
  $("configuration-diff").hidden = true;
  $("compare-status").textContent = "Select two different versions to compare.";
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

    if (!response.ok) throw new Error(`History API returned HTTP ${response.status}`);

    const history = await response.json();
    selectedHistory = history.versions || [];

    $("history-subtitle").textContent = `Ansible inventory host: ${history.inventory_hostname}`;
    $("history-count").textContent = `${history.version_count || 0} versions`;

    const summary = $("history-summary");
    summary.replaceChildren();

    const rows = [
      ["Backup status", history.backup_status],
      ["Available versions", history.version_count ?? 0],
      ["Last successful backup", formatDate(history.last_success_at)],
      ["Last configuration change", formatDate(history.last_change_at)],
      ["Freshness", history.freshness?.status || "UNKNOWN"],
      ["SNMP evidence", history.snmp_evidence || "UNKNOWN"],
      ["Repository revision", history.repository_revision || "Unavailable"],
    ];

    for (const [label, value] of rows) {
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
      card.append(makeElement("small", "", `Blob SHA-1: ${version.blob_sha}`));
      list.append(card);
    }

    if (!selectedHistory.length) {
      list.append(makeElement("p", "backup-empty", "No saved configurations are available."));
    }

    renderVersionSelectors(selectedHistory);
  } catch (error) {
    $("history-subtitle").textContent = "Unable to load history.";
    $("history-summary").replaceChildren(
      makeElement("p", "backup-error", error.message)
    );
    $("history-count").textContent = "Unavailable";
  }
}

async function compareSelectedVersions() {
  const from = $("compare-from").value;
  const to = $("compare-to").value;
  if (!selectedDevice || !from || !to || from === to) return;

  $("compare-versions").disabled = true;
  $("compare-status").textContent = "Comparing saved versions...";
  $("compare-summary").hidden = true;
  $("configuration-diff").hidden = true;

  try {
    const query = new URLSearchParams({
      from_commit: from,
      to_commit: to,
    });

    const response = await fetch(
      `/api/devices/${encodeURIComponent(selectedDevice)}/configuration/diff?${query}`,
      { cache: "no-store" }
    );

    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.detail || `Comparison API returned HTTP ${response.status}`);
    }

    const summary = $("compare-summary");
    summary.replaceChildren();

    const metrics = [
      ["Lines added", result.summary?.added_lines ?? 0],
      ["Lines removed", result.summary?.removed_lines ?? 0],
      ["Redaction matches", result.summary?.redacted_values ?? 0],
      ["Identical", result.summary?.identical ? "Yes" : "No"],
    ];

    for (const [label, value] of metrics) {
      const metric = makeElement("div", "compare-metric");
      metric.append(makeElement("span", "", label));
      metric.append(makeElement("strong", "", value));
      summary.append(metric);
    }

    $("compare-status").textContent =
      `Comparison complete: ${result.from_version.short_commit} → ${result.to_version.short_commit}`;

    const diff = $("configuration-diff");
    diff.textContent = result.diff || "No differences found.";
    diff.hidden = false;
    summary.hidden = false;
  } catch (error) {
    $("compare-status").textContent = `Comparison failed: ${error.message}`;
  } finally {
    updateCompareButton();
  }
}

async function loadBackups() {
  setStatus("Loading backup inventory...");
  $("backup-inventory-message").textContent = "";

  try {
    const response = await fetch("/api/configuration", { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`Backup inventory API returned HTTP ${response.status}`);
    }

    const data = await response.json();
    renderInventory(data);

    $("backup-inventory-message").textContent =
      `${data.devices?.length || 0} Ansible-managed devices · Source: ${data.source || "Unknown"}`;

    $("backup-last-updated").textContent =
      `Updated: ${formatDate(data.generated_at)}`;

    setStatus("Backup inventory loaded");

    if (selectedDevice && backupDevices.some((item) => item.device_id === selectedDevice)) {
      await loadDeviceHistory(selectedDevice);
    } else if (backupDevices.length) {
      await loadDeviceHistory(backupDevices[0].device_id);
    }
  } catch (error) {
    setStatus(`Backup inventory unavailable: ${error.message}`, true);
    $("backup-device-rows").replaceChildren();
    const row = makeElement("tr");
    const cell = makeElement("td", "backup-error", error.message);
    cell.colSpan = 5;
    row.append(cell);
    $("backup-device-rows").append(row);
  }
}

$("refresh-backups").addEventListener("click", loadBackups);
$("compare-versions").addEventListener("click", compareSelectedVersions);
$("compare-from").addEventListener("change", updateCompareButton);
$("compare-to").addEventListener("change", updateCompareButton);

loadBackups();
