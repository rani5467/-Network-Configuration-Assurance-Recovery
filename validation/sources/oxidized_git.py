from pathlib import Path
import re
import subprocess


class OxidizedGitSource:
    def __init__(self, repo="/var/lib/oxidized/repo.git"):
        self.repo = Path(repo)

        if not self.repo.is_dir():
            raise RuntimeError("Oxidized Git repository is not accessible.")

    def _git(self, *args):
        command = ["git", f"--git-dir={self.repo}", *args]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        return result.stdout.rstrip("\n")

    def head(self):
        return self._git("rev-parse", "HEAD")

    def list_devices(self, revision="HEAD"):
        output = self._git("ls-tree", "--name-only", revision)
        return [line for line in output.splitlines() if line]

    def _validate_device(self, device):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", device):
            raise ValueError("Invalid device name.")

    def read_config(self, device, revision="HEAD"):
        self._validate_device(device)
        return self._git("show", f"{revision}:{device}")

    def latest_change(self, device, revision="HEAD"):
        self._validate_device(device)

        output = self._git(
            "log",
            "-1",
            "--format=%H%x1f%cI%x1f%s",
            revision,
            "--",
            device,
        )

        if not output:
            raise RuntimeError(f"No Git history found for {device}.")

        commit, timestamp, subject = output.split("\x1f", 2)

        return {
            "commit": commit,
            "timestamp": timestamp,
            "subject": subject,
        }

    def load_snapshot(self, devices):
        revision = self.head()
        available = set(self.list_devices(revision))
        snapshot = {}

        for device in devices:
            if device not in available:
                raise RuntimeError(
                    f"Device {device} is missing from Oxidized Git."
                )

            snapshot[device] = {
                "config": self.read_config(device, revision),
                "blob_id": self._git(
                    "rev-parse", f"{revision}:{device}"
                ),
                "latest_change": self.latest_change(device, revision),
            }

        return {
            "source": "oxidized-git",
            "revision": revision,
            "devices": snapshot,
        }
