"""Read Cisco configuration snapshots from the private NCA-R local Git repo."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REPO = ROOT / "data" / "config-history"
DEVICE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class LocalGitError(RuntimeError):
    """Raised when the local configuration history cannot be read."""


def device_config_path(device: str) -> str:
    if not DEVICE_PATTERN.fullmatch(device):
        raise ValueError("Invalid device identifier.")
    return f"devices/{device}.cfg"


class LocalGitSource:
    def __init__(self, repo: Path | str = DEFAULT_REPO):
        self.repo = Path(repo).resolve()
        if not self.repo.is_dir() or not (self.repo / ".git").exists():
            raise LocalGitError("Local configuration history is not initialized.")

    def _git(self, *args: str, check: bool = True, strip_trailing_newline: bool = True) -> str:
        try:
            result = subprocess.run(
                ["git", "-C", str(self.repo), *args],
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LocalGitError("Unable to read local configuration history.") from error

        if check and result.returncode != 0:
            raise LocalGitError("Unable to read local configuration history.")
        return result.stdout.rstrip("\n") if strip_trailing_newline else result.stdout

    def head(self) -> str:
        return self._git("rev-parse", "--verify", "HEAD")

    def list_devices(self, revision: str = "HEAD") -> list[str]:
        output = self._git("ls-tree", "--name-only", f"{revision}:devices", check=False)
        if not output:
            return []
        return sorted(
            name[:-4]
            for name in output.splitlines()
            if name.endswith(".cfg") and DEVICE_PATTERN.fullmatch(name[:-4])
        )

    def read_config(self, device: str, revision: str = "HEAD") -> str:
        path = device_config_path(device)
        return self._git("show", f"{revision}:{path}", strip_trailing_newline=False)

    def latest_change(self, device: str, revision: str = "HEAD") -> dict:
        path = device_config_path(device)
        output = self._git(
            "log",
            "-1",
            "--format=%H%x1f%cI%x1f%s",
            revision,
            "--",
            path,
        )
        if not output:
            raise LocalGitError(f"No configuration history exists for {device}.")
        commit, timestamp, subject = output.split("\x1f", 2)
        return {"commit": commit, "timestamp": timestamp, "subject": subject}

    def list_version_commits(self, device: str, revision: str = "HEAD") -> list[str]:
        """Return commits that changed one device configuration."""
        path = device_config_path(device)
        output = self._git(
            "log", "--format=%H", revision, "--", path, check=False
        )
        return [line for line in output.splitlines() if line]

    def version_count(self, device: str, revision: str = "HEAD") -> int:
        """Count saved versions for one device configuration."""
        path = device_config_path(device)
        output = self._git(
            "rev-list", "--count", revision, "--", path, check=False
        )
        return int(output.strip() or "0")

    def blob_id(self, device: str, revision: str = "HEAD") -> str:
        """Return the Git blob identifier for one device configuration."""
        path = device_config_path(device)
        return self._git("rev-parse", f"{revision}:{path}")

    def list_versions(self, device: str, limit: int = 20,
                      revision: str = "HEAD") -> list[dict]:
        """Return recent version metadata without exposing configuration text."""
        if not 1 <= limit <= 50:
            raise ValueError("History limit must be between 1 and 50.")

        path = device_config_path(device)
        output = self._git(
            "log",
            f"-n{limit}",
            "--format=%H%x1f%cI%x1f%s",
            revision,
            "--",
            path,
        )
        versions = []
        for line in output.splitlines():
            parts = line.split("\x1f", 2)
            if len(parts) != 3:
                continue
            commit, timestamp, subject = parts
            versions.append({
                "commit": commit,
                "short_commit": commit[:12],
                "blob_sha": self._git("rev-parse", f"{commit}:{path}"),
                "timestamp": timestamp,
                "subject": subject[:160],
            })
        return versions

    def load_snapshot(self, devices: list[str]) -> dict:
        revision = self.head()
        available = set(self.list_devices(revision))
        snapshot = {}
        for device in devices:
            if device not in available:
                raise LocalGitError(f"No saved configuration exists for {device}.")
            config = self.read_config(device, revision)
            snapshot[device] = {
                "config": config,
                "blob_id": self._git("rev-parse", f"{revision}:{device_config_path(device)}"),
                "latest_change": self.latest_change(device, revision),
            }
        return {"source": "local-git", "revision": revision, "devices": snapshot}
