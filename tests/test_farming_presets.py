import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rok_automation.ui.farming_presets import FarmingPresetStore


class TestFarmingPresetStore(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "farming_presets.json"
        self.store = self.open_store()

    def open_store(self):
        return FarmingPresetStore(self.path, ("enabled",), {"material": ("Iron", "Bone")})

    def test_create_overwrite_and_rename_persist_across_stores(self):
        first = {"enabled": False, "material": "Bone"}
        second = {"enabled": True, "material": "Iron"}
        self.assertEqual(self.store.read(), {})
        self.assertEqual(self.store.create("  Đá  ", first), "Đá")
        other = self.open_store()
        self.assertEqual(other.read(), {"Đá": first})

        other.create("Daily", second)
        other.overwrite("Đá", second)
        self.assertEqual(self.store.rename("Đá", " Stone "), "Stone")
        self.assertEqual(other.read(), {"Stone": second, "Daily": second})
        other.overwrite("Daily", first)
        self.assertEqual(self.store.read(), {"Stone": second, "Daily": first})

    def test_rejects_invalid_names_and_missing_targets(self):
        options = {"enabled": True, "material": "Iron"}
        self.store.create("Daily", options)
        self.store.create("City", options)

        for name in ("  ", " daily "):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.store.create(name, options)
        with self.assertRaises(ValueError):
            self.store.rename("City", "DAILY")
        with self.assertRaises(ValueError):
            self.store.overwrite("Missing", options)

        self.assertEqual(self.store.rename("Daily", "DAILY"), "DAILY")
        self.assertEqual(self.store.read(), {"DAILY": options, "City": options})

    def test_failed_write_preserves_previous_library(self):
        options = {"enabled": True, "material": "Iron"}
        self.store.create("Daily", options)
        with patch("rok_automation.storage.os.fsync", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.store.rename("Daily", "City")
        self.assertEqual(self.store.read(), {"Daily": options})
        self.store.rename("Daily", "City")
        self.assertEqual(self.store.read(), {"City": options})

    def test_competing_store_cannot_write_while_library_is_locked(self):
        options = {"enabled": True, "material": "Iron"}
        other = self.open_store()
        with self.store._edit() as presets:
            presets["Daily"] = options
            with self.assertRaisesRegex(OSError, "Another window"):
                other.create("City", options)
        other.create("City", options)
        self.assertEqual(self.store.read(), {"Daily": options, "City": options})

    def test_invalid_library_is_reported_and_preserved(self):
        invalid = '{"Daily": {"enabled": "yes", "material": "Iron"}}'
        self.path.write_text(invalid, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid farming option values"):
            self.store.create("New", {"enabled": False, "material": "Bone"})
        self.assertEqual(self.path.read_text(encoding="utf-8"), invalid)
