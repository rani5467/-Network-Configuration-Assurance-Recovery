"use strict";

let inventory = [];
let selectedDevice = null;

const rows = document.getElementById("device-rows");
const details = document.getElementById("device-details");

function el(tag, className = "", text = null) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== null) node.textContent = String(text);
    return node;
}

function statusClass(value) {
    if (["AVAILABLE", "STARTED", "PASS_WITHIN_SCOPE"].includes(value)) {
        return "success";
    }
    if (["STOPPED", "STALE", "NOT_AUDITED", "UNKNOWN", "REVIEW_REQUIRED",
         "NOT_APPLICABLE"].includes(value)) {
        return "warning";
    }
    if (["MISSING", "ATTENTION_REQUIRED"].includes(value)) {
        return "danger";
    }
    return "neutral";
}

function badge(value) {
    return el("span", `status ${statusClass(value)}`, value || "UNKNOWN");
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
    document.getElementById("total-devices").textContent = summary.total_devices;
    document.getElementById("network-devices").textContent = summary.network_devices;
    document.getElementById("infrastructure-servers").textContent =
        summary.infrastructure_servers;
    document.getElementById("available-backups").textContent =
        summary.backups_available;
}

function renderRows(filter = "") {
    rows.replaceChildren();

    const query = filter.trim().toLowerCase();
    const visible = inventory.filter(device =>
        [device.id, device.name, device.role, device.platform,
         device.management_ip, device.kind]
            .filter(Boolean)
            .some(value => String(value).toLowerCase().includes(query))
    );

    if (!visible.length) {
        const tr = el("tr");
        tr.append(el("td", "", "No matching devices."));
        tr.firstChild.colSpan = 4;
        rows.append(tr);
        return;
    }

    for (const device of visible) {
        const tr = el("tr", `device-row ${selectedDevice === device.id ? "selected" : ""}`);
        const nameCell = el("td");
        nameCell.append(el("span", "device-name", device.name));
        nameCell.append(el("span", "device-meta",
            `${device.role || device.kind} · ${device.management_ip || "No management IP"}`));
        tr.append(nameCell);

        const gns3Cell = el("td");
        gns3Cell.append(badge(device.gns3.status));
        tr.append(gns3Cell);

        const backupCell = el("td");
        const backupDisplay = device.backup_status === "SUCCESS" &&
            device.backup_freshness === "STALE"
            ? "STALE"
            : device.backup_status;
        backupCell.append(badge(backupDisplay));
        tr.append(backupCell);

        const assuranceCell = el("td");
        assuranceCell.append(badge(device.assurance.status));
        tr.append(assuranceCell);

        tr.addEventListener("click", () => loadDeviceDetails(device.id));
        rows.append(tr);
    }
}


async function renderConfigurationHistory(device, parent) {
    const block = section(parent, "CONFIGURATION HISTORY");
    const url = `/api/devices/${encodeURIComponent(device.id)}/configuration/history`;

    try {
        const response = await fetch(url, { cache: "no-store" });

        if (response.status === 404) {
            block.append(el(
                "p",
                "empty-state",
                "This device is not managed by the NCA-R Ansible backup inventory. Configuration history is not applicable."
            ));
            return;
        }

        if (!response.ok) {
            throw new Error(`History API returned HTTP ${response.status}`);
        }

        const history = await response.json();

        addRow(block, "Backup status", history.backup_status);
        addRow(block, "Available versions", history.version_count);
        addRow(block, "Backup freshness", history.freshness?.status || "UNKNOWN");

        if (!history.versions.length) {
            block.append(el("p", "empty-state", "No configuration versions recorded."));
            return;
        }

        const list = el("div", "version-list");

        for (const version of history.versions) {
            const card = el("article", "version-card");
            const heading = el("div", "version-heading");

            heading.append(el("strong", "", version.short_commit));
            heading.append(el("span", "status success", "SAVED"));
            card.append(heading);

            const date = new Date(version.timestamp);
            const dateText = Number.isNaN(date.getTime())
                ? version.timestamp
                : date.toLocaleString();

            card.append(el("p", "version-meta", `Date: ${dateText}`));
            card.append(el("p", "version-meta", `Change: ${version.subject}`));
            card.append(el("p", "version-meta", `Blob SHA-1: ${version.blob_sha}`));

            list.append(card);
        }

        block.append(list);

        block.append(el(
            "p",
            "empty-state",
            "Configuration content is protected and is not displayed in this history view."
        ));

    } catch (error) {
        block.append(el(
            "p",
            "empty-state",
            `Configuration history unavailable: ${error.message}`
        ));
    }
}

async function loadDeviceDetails(deviceId) {
    selectedDevice = deviceId;
    renderRows(document.getElementById("device-search").value);

    document.getElementById("detail-title").textContent = deviceId;
    document.getElementById("detail-subtitle").textContent = "Loading device details...";
    details.replaceChildren(el("p", "empty-state", "Retrieving device record..."));

    try {
        const response = await fetch(
            `/api/devices/${encodeURIComponent(deviceId)}`,
            { cache: "no-store" }
        );

        if (!response.ok) {
            throw new Error(`Device API returned HTTP ${response.status}`);
        }

        const payload = await response.json();
        const device = payload.device;

        document.getElementById("detail-title").textContent = device.name;
        document.getElementById("detail-subtitle").textContent =
            `${device.role || device.kind} · ${device.platform || "Unknown platform"}`;

        details.replaceChildren();

        const info = section(details, "DEVICE IDENTITY");
        addRow(info, "Device ID", device.id);
        addRow(info, "GNS3 node", device.gns3_name);
        addRow(info, "Category", device.kind);
        addRow(info, "Role", device.role);
        addRow(info, "Vendor", device.vendor);
        addRow(info, "Platform", device.platform);
        addRow(info, "Management IP", device.management_ip);

        const state = section(details, "SOURCE STATUS");
        addRow(state, "GNS3 runtime", device.gns3.status);
        addRow(state, "Discovered", device.gns3.discovered ? "Yes" : "No");
        addRow(state, "Ansible / Local Git backup", device.configuration.backup.status);
        addRow(state, "Backup freshness", device.configuration.backup.freshness?.status || "UNKNOWN");
        addRow(state, "Assurance", device.assurance.status);
        addRow(state, "Checks", device.assurance.checks);

        const backup = device.configuration.backup;
        if (backup.latest_change) {
            addRow(state, "Last configuration change", backup.latest_change.timestamp);
            addRow(state, "Latest commit", backup.latest_change.commit);
        }
        if (backup.revision) {
            addRow(state, "Repository revision", backup.revision);
        }

        await renderConfigurationHistory(device, details);

        const portSection = section(details, `INTERFACES (${device.ports.length})`);
        const portList = el("div", "port-list");

        for (const port of device.ports) {
            const card = el("article", "port-card");
            card.append(el("strong", "", port.name));
            card.append(badge(
                port.connected_in_gns3 ? "LINKED_IN_GNS3" : "UNLINKED"
            ));

            for (const iface of port.intent_interfaces || []) {
                const parts = [iface.name, iface.role, iface.mode].filter(Boolean);

                if (iface.access_vlan !== null && iface.access_vlan !== undefined) {
                    parts.push(`Access VLAN ${iface.access_vlan}`);
                }
                if (iface.native_vlan !== null && iface.native_vlan !== undefined) {
                    parts.push(`Native VLAN ${iface.native_vlan}`);
                }
                if (iface.allowed_vlans) {
                    parts.push(`Allowed VLANs: ${iface.allowed_vlans.join(", ")}`);
                }

                card.append(el("p", "", parts.join(" · ")));
            }

            portList.append(card);
        }
        portSection.append(portList);

        const linkSection = section(details, `CONNECTED LINKS (${device.links.length})`);
        const linkList = el("div", "link-list");

        for (const link of device.links) {
            const card = el("article", "link-card");
            const a = link.endpoint_a;
            const b = link.endpoint_b;
            card.append(el("strong", "", `${a.node}:${a.interface} ↔ ${b.node}:${b.interface}`));
            card.append(el("p", "", `${link.classification} · GNS3: ${link.gns3_state} · Operational: Unverified`));
            linkList.append(card);
        }

        if (device.links.length) {
            linkSection.append(linkList);
        } else {
            linkSection.append(el("p", "empty-state", "No connected links discovered."));
        }

        const assuranceSection = section(details,
            `ASSURANCE RESULTS (${device.assurance.results.length})`);
        const resultList = el("div", "result-list");

        for (const result of device.assurance.results) {
            const card = el("article", "result-card");
            card.append(el("strong", "", `${result.rule} · ${result.status}`));
            card.append(el("p", "", `${result.interface || "Device"} · ${result.detail || "No additional detail"}`));
            resultList.append(card);
        }

        if (device.assurance.results.length) {
            assuranceSection.append(resultList);
        } else {
            assuranceSection.append(
                el("p", "empty-state", "No assurance checks in the latest report scope.")
            );
        }

        const topologyLink = el("a", "device-open-link", "View in Network Topology");
        topologyLink.href = `/topology?device=${encodeURIComponent(device.id)}`;
        details.append(topologyLink);

    } catch (error) {
        document.getElementById("detail-subtitle").textContent = "Unable to load device.";
        details.replaceChildren(el("p", "empty-state", error.message));
    }
}

async function loadInventory() {
    const status = document.getElementById("data-status");
    status.textContent = "Loading inventory...";

    try {
        const response = await fetch("/api/devices", { cache: "no-store" });
        if (!response.ok) throw new Error(`Inventory API returned HTTP ${response.status}`);

        const data = await response.json();
        inventory = data.devices;

        renderSummary(data.summary);
        renderRows(document.getElementById("device-search").value);

        status.textContent = "Inventory data loaded";
        document.getElementById("inventory-message").textContent =
            `${inventory.length} device records · Sources: Network Intent, GNS3 discovery, Ansible + private Local Git, and Validation`;

        document.getElementById("last-updated").textContent =
            `Updated: ${new Date(data.generated_at).toLocaleString()}`;

        if (!selectedDevice) {
            const requestedDevice =
                new URLSearchParams(window.location.search).get("device");

            if (requestedDevice && inventory.some(d => d.id === requestedDevice)) {
                selectedDevice = requestedDevice;
            }
        }

        if (selectedDevice && inventory.some(d => d.id === selectedDevice)) {
            await loadDeviceDetails(selectedDevice);
        } else if (inventory.length) {
            await loadDeviceDetails(inventory[0].id);
        }

    } catch (error) {
        status.textContent = "Inventory unavailable";
        document.getElementById("inventory-message").textContent = error.message;
        console.error("NCA-R inventory error:", error);
    }
}

document.getElementById("refresh-devices").addEventListener("click", loadInventory);
document.getElementById("device-search").addEventListener("input", event => {
    renderRows(event.target.value);
});

loadInventory();
