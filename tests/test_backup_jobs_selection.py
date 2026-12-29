import unittest

from nca_platform.services.backup_jobs import start_backup_run


class BackupSelectionTests(unittest.TestCase):

    def test_empty_selection_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Select at least one device"):
            start_backup_run([], "test-password")

    def test_missing_selection_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Select at least one device"):
            start_backup_run(None, "test-password")


if __name__ == "__main__":
    unittest.main()
