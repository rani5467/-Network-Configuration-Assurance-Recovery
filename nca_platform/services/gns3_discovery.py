import base64
import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


class GNS3APIError(RuntimeError):
    pass


class GNS3Client:
    def __init__(self, base_url, username, password):
        self.base_url = base_url.rstrip("/")
        credentials = f"{username}:{password}".encode()
        self.authorization = "Basic " + base64.b64encode(
            credentials
        ).decode()

    def _get(self, path):
        request = Request(
            self.base_url + path,
            headers={
                "Authorization": self.authorization,
                "Accept": "application/json",
            },
        )

        try:
            with urlopen(request, timeout=15) as response:
                return json.loads(response.read().decode())
        except HTTPError as error:
            raise GNS3APIError(
                f"GNS3 API returned HTTP {error.code}"
            ) from None
        except URLError as error:
            raise GNS3APIError(
                f"GNS3 connection failed: {error.reason}"
            ) from None

    def list_projects(self):
        return self._get("/v2/projects")

    def discover_topology(self, project_id):
        projects = self.list_projects()

        project = next(
            (p for p in projects if p["project_id"] == project_id),
            None,
        )

        if project is None:
            raise GNS3APIError("Selected GNS3 project was not found.")

        nodes_raw = self._get(
            f"/v2/projects/{project_id}/nodes"
        )

        links_raw = self._get(
            f"/v2/projects/{project_id}/links"
        )

        nodes = {}
        port_lookup = {}

        for raw in nodes_raw:
            node_id = raw["node_id"]

            node = {
                "id": node_id,
                "name": raw.get("name", "Unknown"),
                "node_type": raw.get("node_type"),
                "status": raw.get("status"),
                "ports": [],
            }

            for port in raw.get("ports", []):
                normalized_port = {
                    "name": port.get("name"),
                    "short_name": port.get("short_name"),
                    "adapter_number": port.get("adapter_number"),
                    "port_number": port.get("port_number"),
                    "connected": False,
                    "link_id": None,
                }

                node["ports"].append(normalized_port)

                key = (
                    node_id,
                    port.get("adapter_number"),
                    port.get("port_number"),
                )
                port_lookup[key] = normalized_port

            nodes[node_id] = node

        links = []
        warnings = []

        for raw in links_raw:
            link_id = raw["link_id"]
            endpoints = []

            for endpoint in raw.get("nodes", []):
                node_id = endpoint.get("node_id")
                node = nodes.get(node_id)

                if node is None:
                    warnings.append(
                        f"{link_id}: unknown endpoint node {node_id}"
                    )

                adapter = endpoint.get("adapter_number")
                port_number = endpoint.get("port_number")

                port = port_lookup.get(
                    (node_id, adapter, port_number)
                )

                if port is None:
                    warnings.append(
                        f"{link_id}: could not resolve endpoint port"
                    )

                if port is not None:
                    port["connected"] = True
                    port["link_id"] = link_id

                endpoints.append({
                    "node_id": node_id,
                    "node_name": node["name"] if node else "Unknown",
                    "adapter_number": adapter,
                    "port_number": port_number,
                    "interface": (
                        port.get("short_name") or port.get("name")
                        if port else None
                    ),
                })

            suspended = bool(raw.get("suspend", False))

            links.append({
                "id": link_id,
                "type": raw.get("link_type"),
                "suspended": suspended,
                "state": (
                    "SUSPENDED" if suspended
                    else "NOT_SUSPENDED"
                ),
                "endpoints": endpoints,
            })

        return {
            "source": "GNS3 Controller API",
            "view": "GNS3_DISCOVERED",
            "project": {
                "id": project_id,
                "name": project.get("name"),
                "status": project.get("status"),
            },
            "discovered_at": datetime.now(timezone.utc).isoformat(),
            "nodes": list(nodes.values()),
            "links": links,
            "summary": {
                "nodes": len(nodes),
                "links": len(links),
                "ports": sum(
                    len(node["ports"]) for node in nodes.values()
                ),
                "warnings": len(warnings),
            },
            "warnings": warnings,
        }
