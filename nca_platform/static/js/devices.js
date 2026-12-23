"use strict";

let inventory = [];
let selectedDevice = null;

const $ = (id) => document.getElementById(id);
const rows = $("device-rows");
const details = $("device-details");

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

function stateClass(value) {
  const key = String(value || "").toUpperCase();
  if (["SUCCESS", "FRESH", "STARTED", "PASS", "PASS_WITHIN_SCOPE"].includes(key)) return "good";
  if (["STALE", "STOPPED", "NOT_AUDITED", "NOT_APPLICABLE", "UNKNOWN", "REVIEW_REQUIRED", "MANUAL_REVIEW"].includes(key)) return "warn";
  if (["MISSING", "FAILED_LAST_ATTEMPT", "HISTORY_ERROR", "ATTENTION_REQUIRED", "FAIL"].includes(key)) return "bad";
  return "muted";
}

function badge(value, label = value) {
  return el("span", `state state-${stateClass(value)}`, label || "Unknown");
}

function backupDisplay(device) {
  if (device.backup_status === "SUCCESS" && device.backup_freshness === "STALE") return "STALE";
  return device.backup_status || "UNKNOWN";
}

function addRow(parent, label, value) {
  const row = el("div", "detail-row");
  row.append(el("span", "", label));
  row.append(el("strong", "", value ?? "—"));
  parent.append(row);
}

function section(parent, title) {
  const block = el("section", "detail-section");
  block.append(el("h3", "", title));
  parent.append(block);
  return block;
}

function renderSummary(summary) {
  $("total-devices").textContent = summary.total_devices ?? "—";
  $("network-devices").textContent = summary.network_devices ?? "—";
  $("infrastructure-servers").textContent = summary.infrastructure_servers ?? "—";
  $("available-backups").textContent = summary.backups_available ?? "—";
}

function needsAttention(device) {
  return !["SUCCESS"].includes(device.backup_status) ||
    device.backup_freshness === "STALE" ||
    device.assurance?.status === "ATTENTION_REQUIRED";
}

function matchesFilter(device, filter) {
  if (filter === "attention") return needsAttention(device);
  if (filter === "fresh") return device.backup_status === "SUCCESS" &&
    device.backup_freshness === "FRESH";
  if (filter === "not-audited") return device.assurance?.status === "NOT_AUDITED";
  return true;
}

function renderRows() {
  rows.replaceChildren();
  const query = $("device-search").value.trim().toLowerCase();
  const filter = $("device-filter").value;

  const visible = inventory.filter((device) => {
    const matchesQuery = [
      device.id, device.name, device.role, device.platform,
      device.management_ip, device.kind, device.vendor,
    ].filter(Boolean).some(value => String(value).toLowerCase().includes(query));
    return matchesQuery && matchesFilter(device, filter);
  });

  if (!visible.length) {
    const tr = el("tr");
    const cell = el("td", "empty-cell", "No devices match this search or filter.");
    cell.colSpan = 7;
    tr.append(cell);
    rows.append(tr);
    return;
  }

  for (const device of visible) {
    const tr = el("tr", `device-row ${selectedDevice === device.id ? "selected" : ""}`);
    tr.tabIndex = 0;
    tr.setAttribute("role", "button");
    tr.setAttribute("aria-label", `Open ${device.id} details`);

    const name = el("td");
    name.append(el("a", "primary-cell-link", device.name || device.id));
    name.firstChild.href = `/devices?device=${encodeURIComponent(device.id)}`;
    name.append(el("small", "", `${device.role || device.kind || "Device"} · ${device.vendor || "Unknown vendor"}`));
    tr.append(name);

    tr.append(el("td", "mono-cell", device.management_ip || "—"));
    tr.append(el("td", "", device.platform || "—"));
    tr.append(Object.assign(el("td"), { }));
    tr.lastChild.append(badge(device.gns3?.status || "UNKNOWN"));
    const backup = el("td");
    backup.append(badge(backupDisplay(device)));
    tr.append(backup);
    const assurance = el("td");
    assurance.append(badge(device.assurance?.status || "NOT_AUDITED"));
    tr.append(assurance);
    const action = el("td");
    const open = el("a", "row-action", "Open");
    open.href = `/devices?device=${encodeURIComponent(device.id)}`;
    action.append(open);
    tr.append(action);

    const openDetails = () => loadDeviceDetails(device.id);
    tr.addEventListener("click", (event) => {
      if (event.target.closest("a")) {
        event.preventDefault();
      }
      openDetails();
    });
    tr.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openDetails();
      }
    });
    rows.append(tr);
  }
}

function addActionLink(parent, label, href) {
  const link = el("a", "button button-secondary", label);
  link.href = href;
  parent.append(link);
}

async function renderConfigurationHistory(device, parent) {
  const block = section(parent, "SAVED CONFIGURATION");
  try {
    const response = await fetch(
      `/api/devices/${encodeURIComponent(device.id)}/configuration/history`,
      { cache: "no-store" }
    );
    if (response.status === 404) {
      block.append(el("p", "empty-note", "This device is not part of the Ansible backup inventory."));
      return;
    }
    if (!response.ok) throw new Error(`History API returned HTTP ${response.status}`);

    const history = await response.json();
    addRow(block, "Backup result", history.backup_status);
    addRow(block, "Freshness", history.freshness?.status || "UNKNOWN");
    addRow(block, "Saved versions", history.version_count ?? 0);
    addRow(block, "Last successful backup", dateText(history.last_success_at));
    addRow(block, "Last configuration change", dateText(history.last_change_at));

    const list = history.versions || [];
    if (!list.length) {
      block.append(el("p", "empty-note", "No saved configuration versions are available."));
      return;
    }
    const versionList = el("div", "version-list");
    for (const version of list.slice(0, 5)) {
      const item = el("article", "version-card");
      const head = el("div", "version-heading");
      head.append(el("strong", "", version.short_commit));
      head.append(el("span", "", dateText(version.timestamp)));
      item.append(head);
      item.append(el("p", "version-meta", version.subject || "Backup snapshot"));
      versionList.append(item);
    }
    block.append(versionList);
    addActionLink(block, "Open backup history", `/backups?device=${encodeURIComponent(device.id)}`);
  } catch (error) {
    block.append(el("p", "empty-note error-text", `Configuration history unavailable: ${error.message}`));
  }
}

async function loadDeviceDetails(deviceId) {
  selectedDevice = deviceId;
  renderRows();
  $("detail-title").textContent = deviceId;
  $("detail-subtitle").textContent = "Loading device details…";
  details.replaceChildren(el("p", "empty-note", "Retrieving device record…"));

  try {
    const response = await fetch(
      `/api/devices/${encodeURIComponent(deviceId)}`,
      { cache: "no-store" }
    );
    if (!response.ok) throw new Error(`Device API returned HTTP ${response.status}`);

    const payload = await response.json();
    const device = payload.device;
    $("detail-title").textContent = device.name || device.id;
    $("detail-subtitle").textContent =
      `${device.role || device.kind} · ${device.platform || "Unknown platform"}`;
    details.replaceChildren();

    const actions = el("div", "detail-actions");
    addActionLink(actions, "Backups", `/backups?device=${encodeURIComponent(device.id)}`);
    addActionLink(actions, "Topology", `/topology?device=${encodeURIComponent(device.id)}`);
    details.append(actions);

    const identity = section(details, "IDENTITY & MANAGEMENT");
    addRow(identity, "Device ID", device.id);
    addRow(identity, "GNS3 node", device.gns3_name);
    addRow(identity, "Role", device.role);
    addRow(identity, "Vendor", device.vendor);
    addRow(identity, "Platform", device.platform);
    addRow(identity, "Management IP", device.management_ip);

    const status = section(details, "OPERATIONAL STATUS");
    addRow(status, "GNS3 runtime", device.gns3?.status);
    addRow(status, "Discovered in GNS3", device.gns3?.discovered ? "Yes" : "No");
    addRow(status, "Ansible backup", device.configuration?.backup?.status);
    addRow(status, "Backup freshness", device.configuration?.backup?.freshness?.status || "UNKNOWN");
    addRow(status, "Assurance", device.assurance?.status);
    addRow(status, "Validation checks", device.assurance?.checks ?? 0);

    await renderConfigurationHistory(device, details);

    const ports = device.ports || [];
    const portSection = section(details, `INTERFACES (${ports.length})`);
    if (!ports.length) {
      portSection.append(el("p", "empty-note", "No interface data was returned."));
    } else {
      const list = el("div", "compact-record-list");
      for (const port of ports) {
        const card = el("article", "compact-record");
        const title = el("div", "record-title");
        title.append(el("strong", "", port.name));
        title.append(badge(port.connected_in_gns3 ? "STARTED" : "UNKNOWN",
          port.connected_in_gns3 ? "Linked in GNS3" : "Unlinked"));
        card.append(title);
        for (const iface of port.intent_interfaces || []) {
          const parts = [iface.role, iface.mode].filter(Boolean);
          if (iface.access_vlan !== null && iface.access_vlan !== undefined) parts.push(`Access VLAN ${iface.access_vlan}`);
          if (iface.native_vlan !== null && iface.native_vlan !== undefined) parts.push(`Native VLAN ${iface.native_vlan}`);
          if (iface.allowed_vlans) parts.push(`Allowed VLANs ${iface.allowed_vlans.join(", ")}`);
          if (parts.length) card.append(el("p", "record-meta", parts.join(" · ")));
        }
        list.append(card);
      }
      portSection.append(list);
    }

    const links = device.links || [];
    const linkSection = section(details, `CONNECTED LINKS (${links.length})`);
    if (!links.length) {
      linkSection.append(el("p", "empty-note", "No connected links discovered."));
    } else {
      const list = el("div", "compact-record-list");
      for (const link of links) {
        const card = el("article", "compact-record");
        const a = link.endpoint_a || {};
        const b = link.endpoint_b || {};
        card.append(el("strong", "", `${a.node}:${a.interface} ↔ ${b.node}:${b.interface}`));
        card.append(el("p", "record-meta", `${link.classification} · GNS3: ${link.gns3_state} · Operational state not verified`));
        list.append(card);
      }
      linkSection.append(list);
    }

    const results = device.assurance?.results || [];
    const auditSection = section(details, `ASSURANCE RESULTS (${results.length})`);
    if (!results.length) {
      auditSection.append(el("p", "empty-note", "No checks are included for this device in the latest report."));
    } else {
      const list = el("div", "compact-record-list");
      for (const result of results) {
        const card = el("article", "compact-record");
        const title = el("div", "record-title");
        title.append(el("strong", "", result.rule));
        title.append(badge(result.status));
        card.append(title);
        card.append(el("p", "record-meta", `${result.interface || "Device"} · ${result.detail || "No additional detail"}`));
        list.append(card);
      }
      auditSection.append(list);
    }
  } catch (error) {
    $("detail-subtitle").textContent = "Unable to load device.";
    details.replaceChildren(el("p", "empty-note error-text", error.message));
  }
}

async function loadInventory() {
  $("data-status").textContent = "Refreshing inventory…";
  try {
    const response = await fetch("/api/devices", { cache: "no-store" });
    if (!response.ok) throw new Error(`Inventory API returned HTTP ${response.status}`);
    const data = await response.json();
    inventory = data.devices || [];
    renderSummary(data.summary || {});
    renderRows();
    $("data-status").textContent = "Inventory loaded";
    $("inventory-message").textContent =
      `${inventory.length} device records · Sources: Network Intent, GNS3, Ansible + private Local Git, and Validation`;
    $("last-updated").textContent =
      `Updated ${dateText(data.generated_at)}`;

    const requested = new URLSearchParams(window.location.search).get("device");
    if (requested && inventory.some(item => item.id === requested)) {
      await loadDeviceDetails(requested);
    } else if (selectedDevice && inventory.some(item => item.id === selectedDevice)) {
      await loadDeviceDetails(selectedDevice);
    } else if (inventory.length) {
      await loadDeviceDetails(inventory[0].id);
    }
  } catch (error) {
    $("data-status").textContent = "Inventory unavailable";
    $("inventory-message").textContent = error.message;
    rows.replaceChildren();
    const tr = el("tr");
    const cell = el("td", "empty-cell error-text", error.message);
    cell.colSpan = 7;
    tr.append(cell);
    rows.append(tr);
  }
}

$("refresh-devices").addEventListener("click", loadInventory);
$("device-search").addEventListener("input", renderRows);
$("device-filter").addEventListener("change", renderRows);

loadInventory();
