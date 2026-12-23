"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";

const POSITIONS = {
    "R1": { x: 440, y: 85 },
    "SW1": { x: 440, y: 280 },
    "SW2": { x: 440, y: 500 },
    "MASTER-DEB12-1": { x: 745, y: 280 },
    "PC1": { x: 145, y: 175 },
    "PC2": { x: 145, y: 390 },
    "PC3": { x: 745, y: 435 },
    "PC4": { x: 745, y: 570 }
};

const NODE_WIDTH = 150;
const NODE_HEIGHT = 68;

let topologyData = null;
let selectedNode = null;
let selectedLink = null;

const canvas = document.getElementById("topology-canvas");

function svgElement(tag, attributes = {}, text = null) {
    const element = document.createElementNS(SVG_NS, tag);

    for (const [key, value] of Object.entries(attributes)) {
        element.setAttribute(key, String(value));
    }

    if (text !== null) {
        element.textContent = String(text);
    }

    return element;
}

function htmlElement(tag, className, text = null) {
    const element = document.createElement(tag);

    if (className) {
        element.className = className;
    }

    if (text !== null) {
        element.textContent = String(text);
    }

    return element;
}

function setText(id, value) {
    document.getElementById(id).textContent = String(value);
}

function nodePosition(nodeName) {
    return POSITIONS[nodeName] || { x: 450, y: 325 };
}

function nodeStyle(node) {
    if (node.kind === "management_server") return "server";
    if (node.kind === "lab_endpoint") return "endpoint";
    if (node.kind === "managed_network_device") return "managed";
    return "";
}

function linkStyle(classification) {
    return String(classification || "unclassified")
        .toLowerCase()
        .replaceAll("_", "-");
}

function makeLinkLabel(link) {
    return `${link.endpoint_a.interface} ↔ ${link.endpoint_b.interface}`;
}

function updateSummary(summary) {
    setText("count-nodes", summary.nodes);
    setText("count-ports", summary.ports);
    setText("count-matched", summary.matched);
    setText("count-extra", summary.discovered_only);
    setText("count-missing", summary.missing);
}

function getMissingLinks() {
    return (topologyData.expected_links || [])
        .filter(link => link.status === "MISSING")
        .map(link => {
            const [deviceA, interfaceA] = link.endpoint_a.split(":", 2);
            const [deviceB, interfaceB] = link.endpoint_b.split(":", 2);

            const nodeA = topologyData.nodes.find(
                node => node.intent_id === deviceA
            );
            const nodeB = topologyData.nodes.find(
                node => node.intent_id === deviceB
            );

            if (!nodeA || !nodeB) return null;

            return {
                id: `missing:${link.intent_link_id}`,
                endpoint_a: {
                    node: nodeA.name,
                    interface: interfaceA
                },
                endpoint_b: {
                    node: nodeB.name,
                    interface: interfaceB
                },
                classification: "MISSING",
                gns3_state: "NOT_DISCOVERED",
                suspended: null
            };
        })
        .filter(Boolean);
}

function drawLink(link) {
    const a = nodePosition(link.endpoint_a.node);
    const b = nodePosition(link.endpoint_b.node);

    const path = svgElement("path", {
        d: `M ${a.x} ${a.y} L ${b.x} ${b.y}`,
        class: [
            "topology-link",
            linkStyle(link.classification),
            selectedLink === link.id ? "selected" : ""
        ].join(" "),
        "data-link-id": link.id,
        tabindex: "0",
        role: "button",
        "aria-label": `${link.endpoint_a.node} to ${link.endpoint_b.node}`
    });

    const title = svgElement(
        "title",
        {},
        `${link.endpoint_a.node}:${link.endpoint_a.interface} to ${link.endpoint_b.node}:${link.endpoint_b.interface}`
    );

    path.appendChild(title);

    path.addEventListener("click", () => selectLink(link));
    path.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            selectLink(link);
        }
    });

    canvas.appendChild(path);

    const middleX = (a.x + b.x) / 2;
    const middleY = (a.y + b.y) / 2 - 9;

    const label = svgElement("text", {
        x: middleX,
        y: middleY,
        class: "link-label"
    }, makeLinkLabel(link));

    canvas.appendChild(label);
}

function drawNode(node) {
    const position = nodePosition(node.name);

    const group = svgElement("g", {
        class: [
            "topology-node",
            nodeStyle(node),
            selectedNode === node.name ? "selected" : ""
        ].join(" "),
        transform: `translate(${position.x}, ${position.y})`,
        tabindex: "0",
        role: "button",
        "aria-label": `Select device ${node.name}`
    });

    group.appendChild(svgElement("rect", {
        x: -NODE_WIDTH / 2,
        y: -NODE_HEIGHT / 2,
        width: NODE_WIDTH,
        height: NODE_HEIGHT,
        class: "node-box"
    }));

    group.appendChild(svgElement("text", {
        x: 0,
        y: -9,
        class: "node-name"
    }, node.name));

    group.appendChild(svgElement("text", {
        x: 0,
        y: 9,
        class: "node-meta"
    }, node.role || node.platform || node.kind));

    group.appendChild(svgElement("text", {
        x: 0,
        y: 25,
        class: `node-runtime ${node.gns3_runtime.toLowerCase()}`
    }, `GNS3: ${node.gns3_runtime}`));

    const title = svgElement("title", {},
        `${node.name} · ${node.gns3_runtime} · ${node.ports.length} ports`
    );
    group.appendChild(title);

    group.addEventListener("click", () => selectNode(node));
    group.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            selectNode(node);
        }
    });

    canvas.appendChild(group);
}

function renderTopology() {
    canvas.replaceChildren();

    const links = [
        ...topologyData.links,
        ...getMissingLinks()
    ];

    for (const link of links) {
        drawLink(link);
    }

    for (const node of topologyData.nodes) {
        drawNode(node);
    }
}

function addDetailSection(parent, title) {
    const section = htmlElement("section", "detail-section");
    section.appendChild(htmlElement("h3", "", title));
    parent.appendChild(section);
    return section;
}

function addDetailRow(parent, label, value) {
    const row = htmlElement("div", "detail-row");
    row.appendChild(htmlElement("span", "", label));
    row.appendChild(htmlElement("strong", "", value ?? "—"));
    parent.appendChild(row);
}

function showNodeDetails(node) {
    setText("details-title", node.name);
    setText("details-hint", "Device and interface information from NCA-R sources.");

    const content = document.getElementById("details-content");
    content.replaceChildren();

    const device = addDetailSection(content, "DEVICE INFORMATION");

    addDetailRow(device, "Device ID", node.intent_id || node.id);
    addDetailRow(device, "Category", node.kind);
    addDetailRow(device, "Role", node.role);
    addDetailRow(device, "Vendor", node.vendor);
    addDetailRow(device, "Platform", node.platform);
    addDetailRow(device, "Management IP", node.management_ip);
    addDetailRow(device, "GNS3 Runtime", node.gns3_runtime);
    addDetailRow(device, "Ansible backup", node.backup_status || "UNKNOWN");
    addDetailRow(device, "Backup freshness", node.backup_freshness || "UNKNOWN");
    addDetailRow(device, "Saved versions", node.backup_version_count ?? 0);

    const portSection = addDetailSection(
        content,
        `INTERFACES (${node.ports.length})`
    );

    const list = htmlElement("div", "port-list");

    for (const port of node.ports) {
        const item = htmlElement("div", "port-item");
        item.appendChild(htmlElement("strong", "", port.name));

        const attachment = port.connected_in_gns3
            ? "Linked in GNS3"
            : "No GNS3 link";

        item.appendChild(htmlElement("p", "", attachment));

        for (const iface of port.intent_interfaces || []) {
            const parts = [
                iface.name,
                iface.role,
                iface.mode
            ].filter(Boolean);

            if (iface.access_vlan !== null &&
                iface.access_vlan !== undefined) {
                parts.push(`Access VLAN ${iface.access_vlan}`);
            }

            if (iface.native_vlan !== null &&
                iface.native_vlan !== undefined) {
                parts.push(`Native VLAN ${iface.native_vlan}`);
            }

            if (iface.allowed_vlans) {
                parts.push(
                    `Allowed VLANs: ${iface.allowed_vlans.join(", ")}`
                );
            }

            item.appendChild(
                htmlElement("p", "", parts.join(" · "))
            );
        }

        list.appendChild(item);
    }

    portSection.appendChild(list);

    const note = htmlElement(
        "p",
        "message",
        "GNS3 attachment does not prove the physical or operational interface state."
    );
    content.appendChild(note);

    if (node.intent_id) {
        const action = document.createElement("a");
        action.href = `/devices?device=${encodeURIComponent(node.intent_id)}`;
        action.className = "device-open-link";
        action.textContent = "Open full device record";
        content.appendChild(action);
    }
}

function showLinkDetails(link) {
    setText("details-title", "Link details");
    setText("details-hint", "Connection information from topology reconciliation.");

    const content = document.getElementById("details-content");
    content.replaceChildren();

    const section = addDetailSection(content, "ENDPOINT A");
    addDetailRow(section, "Device", link.endpoint_a.node);
    addDetailRow(section, "Interface", link.endpoint_a.interface);

    const second = addDetailSection(content, "ENDPOINT B");
    addDetailRow(second, "Device", link.endpoint_b.node);
    addDetailRow(second, "Interface", link.endpoint_b.interface);

    const state = addDetailSection(content, "RECONCILIATION");
    addDetailRow(state, "Classification", link.classification);
    addDetailRow(state, "GNS3 State", link.gns3_state);
    addDetailRow(
        state,
        "Suspended",
        link.suspended === null ? "Not applicable" : String(link.suspended)
    );
    addDetailRow(state, "Operational State", "Unverified");
}

function selectNode(node) {
    selectedNode = node.name;
    selectedLink = null;
    renderTopology();
    showNodeDetails(node);
}

function selectLink(link) {
    selectedLink = link.id;
    selectedNode = null;
    renderTopology();
    showLinkDetails(link);
}

async function loadTopology() {
    const status = document.getElementById("data-status");
    const message = document.getElementById("topology-message");

    status.textContent = "Loading...";
    message.textContent = "Retrieving topology data from NCA-R API...";

    try {
        const response = await fetch("/api/topology/view", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error(`API returned HTTP ${response.status}`);
        }

        const data = await response.json();

        if (!Array.isArray(data.nodes) || !Array.isArray(data.links)) {
            throw new Error("Invalid topology response format");
        }

        topologyData = data;
        updateSummary(data.summary);
        renderTopology();

        const requestedDevice =
            new URLSearchParams(window.location.search).get("device");

        if (requestedDevice) {
            const requestedNode = data.nodes.find(
                node => node.intent_id === requestedDevice ||
                        node.name === requestedDevice
            );

            if (requestedNode) {
                selectNode(requestedNode);
            }
        }

        status.textContent = "Data source: GNS3 + Intent";
        message.textContent =
            `${data.nodes.length} nodes and ${data.links.length} discovered links loaded.`;

        setText(
            "last-updated",
            `Last updated: ${new Date(data.discovered_at || Date.now()).toLocaleString()}`
        );

        if (selectedNode) {
            const node = data.nodes.find(n => n.name === selectedNode);
            if (node) showNodeDetails(node);
        } else if (selectedLink) {
            const link = [
                ...data.links,
                ...getMissingLinks()
            ].find(item => item.id === selectedLink);

            if (link) showLinkDetails(link);
        }

    } catch (error) {
        status.textContent = "Data unavailable";
        message.textContent = error.message;
        console.error("NCA-R topology loading failed:", error);
    }
}

document
    .getElementById("refresh-topology")
    .addEventListener("click", loadTopology);

loadTopology();
