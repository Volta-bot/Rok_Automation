import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from rok_automation.ui.farming_presets import FarmingPresetStore, PresetLoading, StartupPreset, TimedPreset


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
        self.store.set_startup(enabled=True, name="Daily")
        with patch("rok_automation.storage.os.fsync", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.store.rename("Daily", "City")
        self.assertEqual(self.store.read(), {"Daily": options})
        self.assertEqual(self.store.read_loading()[0].startup, StartupPreset(True, "Daily"))
        self.store.rename("Daily", "City")
        self.assertEqual(self.store.read(), {"City": options})

    def test_competing_store_cannot_write_while_library_is_locked(self):
        options = {"enabled": True, "material": "Iron"}
        other = self.open_store()
        with self.store._edit() as library:
            library.presets["Daily"] = options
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

    def test_legacy_libraries_and_shared_preferences_survive_rename_and_reload(self):
        options = {"enabled": False, "material": "Bone"}
        # A preset called "version" is valid in the original unversioned file.
        self.path.write_text('{"version": {"enabled": false, "material": "Bone"}}', encoding="utf-8")
        self.assertEqual(self.store.read_loading(), (PresetLoading(), {"version": options}))
        self.path.write_text(json.dumps({
            "version": 1, "presets": {"version": options, "Other": options},
            "startup": {"master": {"enabled": True, "name": "version"},
                        "single": {"enabled": True, "name": "Other"}},
        }), encoding="utf-8")
        other = self.open_store()
        self.assertEqual(other.read_loading()[0].startup, StartupPreset(True, "version"))
        other.set_timed(enabled=True, name="version", start=23 * 60, end=60)

        self.store.rename("version", "Daily")
        loading, presets = self.open_store().read_loading()
        self.assertEqual(presets, {"Daily": options, "Other": options})
        self.assertEqual(loading.startup, StartupPreset(False, "Daily"))
        self.assertEqual(loading.timed, TimedPreset(True, "Daily", 23 * 60, 60))
        other.set_startup(enabled=True)
        self.assertEqual(self.store.read_loading()[0].timed, TimedPreset(False, "Daily", 23 * 60, 60))
        self.store.set_timed(name="Other", start=22 * 60, end=120)
        self.assertEqual(other.read_loading()[0], PresetLoading(
            StartupPreset(True, "Daily"), TimedPreset(False, "Other", 22 * 60, 120),
        ))
        self.store.set_timed(enabled=True)
        self.assertEqual(other.read_loading()[0], PresetLoading(
            StartupPreset(False, "Daily"), TimedPreset(True, "Other", 22 * 60, 120),
        ))
        with self.assertRaisesRegex(ValueError, "no longer available"):
            self.store.set_startup(name="version")

    def test_presets_from_early_healing_builds_ignore_the_old_healing_option(self):
        store = self.open_store()
        self.path.write_text(json.dumps({
            "version": 2,
            "presets": {"Daily": {"enabled": True, "material": "Iron", "opt_auto_heal": True}},
            "loading": {
                "startup": {"enabled": False, "name": None},
                "timed": {"enabled": False, "name": None, "start": 360, "end": 420},
            },
        }), encoding="utf-8")
        self.assertEqual(store.read(), {
            "Daily": {"enabled": True, "material": "Iron"},
        })
        with self.assertRaisesRegex(ValueError, "invalid farming option values"):
            store.create("Invalid", {"enabled": True, "material": "Iron", "opt_auto_heal": True})

    def test_timed_windows_include_start_exclude_end_and_keep_the_same_day_across_midnight(self):
        overnight = TimedPreset(True, "Night", 23 * 60 + 30, 60)
        self.assertIsNone(overnight.window_day(datetime(2026, 12, 23, 23, 29)))
        self.assertEqual(overnight.window_day(datetime(2026, 12, 23, 23, 30)), date(2026, 12, 23))
        self.assertEqual(overnight.window_day(datetime(2026, 12, 24, 0, 59)), date(2026, 12, 23))
        self.assertIsNone(overnight.window_day(datetime(2026, 12, 24, 1, 0)))

        daytime = TimedPreset(True, "Day", 6 * 60, 7 * 60)
        self.assertEqual(daytime.window_day(datetime(2026, 12, 24, 6, 0)), date(2026, 12, 24))
        self.assertIsNone(daytime.window_day(datetime(2026, 12, 24, 7, 0)))
        self.assertIsNone(TimedPreset(start=0, end=0).window_day(datetime(2026, 12, 24)))
        with self.assertRaisesRegex(ValueError, "valid 24-hour"):
            self.store.set_timed(start=1440)
