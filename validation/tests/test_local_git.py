"""Tests for the private Local Git configuration repository adapter."""

from pathlib import Path
import subprocess
import tempfile
import unittest

from validation.sources.local_git import LocalGitError, LocalGitSource


class LocalGitSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name) / "history"
        self.repo.mkdir()
        self._git("init")
        self._git("config", "user.name", "NCA-R Tests")
        self._git("config", "user.email", "tests@nca-r.local")
        (self.repo / "devices").mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def _commit(self, content, message):
        config = self.repo / "devices" / "R1.cfg"
        config.write_text(content, encoding="utf-8")
        self._git("add", "devices/R1.cfg")
        self._git("commit", "-m", message)
        return self._git("rev-parse", "HEAD")

    def test_history_and_snapshot_metadata_share_one_repository_api(self):
        first = self._commit("hostname R1\n", "initial")
        second = self._commit("hostname R1\ninterface Gi0/0\n", "add interface")

        source = LocalGitSource(self.repo)
        versions = source.list_versions("R1", limit=10)

        self.assertEqual(source.head(), second)
        self.assertEqual(source.list_devices(), ["R1"])
        self.assertEqual(source.list_version_commits("R1"), [second, first])
        self.assertEqual(source.version_count("R1"), 2)
        self.assertEqual(source.blob_id("R1"), versions[0]["blob_sha"])
        self.assertEqual(versions[0]["commit"], second)
        self.assertEqual(source.read_config("R1", first), "hostname R1\n")

    def test_device_path_validation_rejects_path_traversal(self):
        source = LocalGitSource(self.repo)
        with self.assertRaises(ValueError):
            source.read_config("../outside")

    def test_version_limit_is_validated(self):
        source = LocalGitSource(self.repo)
        with self.assertRaises(ValueError):
            source.list_versions("R1", limit=0)


if __name__ == "__main__":
    unittest.main()
