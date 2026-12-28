import json
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from rok_automation.settings import SETTINGS_PATH_ENV, preference_enabled, set_preference
from rok_automation.ui.farming_presets import (
    FarmingPresetStore, PresetLoading, PresetOccurrence, PresetWindow, StartupPreset, TimedPreset, TimedSchedule,
)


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

    def test_shared_config_preserves_legacy_flags_and_preset_loading(self):
        config = self.path.with_name("settings.json")
        store = FarmingPresetStore(config, self.store.boolean_options, self.store.choices)
        self.path.write_text(json.dumps({
            "version": 1,
            "presets": {"Daily": {"enabled": True, "material": "Bone"}},
            "startup": {"master": {"enabled": True, "name": "Daily"}},
        }), encoding="utf-8")
        legacy_flags = ("restart_rok_disabled.flag", "error_png.flag", "save_logs.flag",
                        "auto_heal.flag", "cuda_ocr.flag", "link_with_emulator.flag")
        for filename in legacy_flags:
            config.with_name(filename).touch()

        with patch.dict(os.environ, {SETTINGS_PATH_ENV: str(config)}):
            self.assertTrue(preference_enabled("link_with_emulator"))
            self.assertEqual(store.read_loading()[0].startup, StartupPreset(True, "Daily"))
            set_preference("link_with_emulator", False)
            store.rename("Daily", "City")
            self.assertEqual(store.read_loading()[0].startup, StartupPreset(True, "City"))
            self.assertFalse(preference_enabled("link_with_emulator"))
            self.assertFalse(preference_enabled("restart_rok"))
            for preference in ("error_png", "save_logs", "auto_heal", "cuda_ocr"):
                self.assertTrue(preference_enabled(preference))

        saved = json.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(saved["loading"]["startup"]["name"], "City")
        self.assertFalse(saved["preferences"]["link_with_emulator"])
        self.assertTrue(all(config.with_name(filename).is_file() for filename in legacy_flags))

    def test_preference_and_preset_writes_use_the_same_lock(self):
        with patch.dict(os.environ, {SETTINGS_PATH_ENV: str(self.path)}):
            with self.store._edit():
                with self.assertRaisesRegex(OSError, "Another window"):
                    set_preference("link_with_emulator", True)
            set_preference("link_with_emulator", True)
            self.store.create("Daily", {"enabled": False, "material": "Iron"})
            self.assertTrue(preference_enabled("link_with_emulator"))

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
        other.save_schedule(
            TimedSchedule("version", (PresetWindow("version", 23 * 60, 60), PresetWindow("version", 300, 360))),
            expected=TimedSchedule(), enable=True,
        )

        self.store.rename("version", "Daily")
        loading, presets = self.open_store().read_loading()
        self.assertEqual(presets, {"Daily": options, "Other": options})
        self.assertEqual(loading.startup, StartupPreset(False, "Daily"))
        renamed = TimedSchedule("Daily", (PresetWindow("Daily", 300, 360), PresetWindow("Daily", 23 * 60, 60)))
        self.assertEqual(loading.timed, TimedPreset(True, renamed))
        other.set_startup(enabled=True)
        self.assertEqual(self.store.read_loading()[0].timed, TimedPreset(False, renamed))
        updated = TimedSchedule("Other", (PresetWindow("Other", 22 * 60, 120),))
        self.store.save_schedule(updated, expected=renamed)
        self.assertEqual(other.read_loading()[0], PresetLoading(
            StartupPreset(True, "Daily"), TimedPreset(False, updated),
        ))
        other.set_timed(enabled=True)
        self.assertEqual(self.store.read_loading()[0], PresetLoading(
            StartupPreset(False, "Daily"), TimedPreset(True, updated),
        ))
        with self.assertRaisesRegex(ValueError, "no longer available"):
            self.store.set_startup(name="version")

    def test_version_two_keeps_a_valid_timed_window_until_a_default_is_saved(self):
        payload = {
            "version": 2,
            "presets": {"Night": {"enabled": True, "material": "Iron"}},
            "loading": {
                "startup": {"enabled": False, "name": "Night"},
                "timed": {"enabled": True, "name": "Night", "start": 1380, "end": 60},
            },
        }
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        window = PresetWindow("Night", 1380, 60)
        legacy = TimedSchedule(windows=(window,))
        self.assertEqual(self.store.read_loading()[0], PresetLoading(
            StartupPreset(False, "Night"), TimedPreset(True, legacy),
        ))
        with self.subTest("zero-length legacy rule"):
            invalid = json.loads(json.dumps(payload))
            invalid["loading"]["timed"]["end"] = 1380
            self.path.write_text(json.dumps(invalid), encoding="utf-8")
            self.assertEqual(self.store.read_loading()[0].timed, TimedPreset(True))
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        updated = TimedSchedule("Night", (window,))
        self.store.save_schedule(updated, expected=legacy)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["version"], 4)
        self.assertEqual(self.open_store().read_loading()[0].timed, TimedPreset(True, updated))

    def test_version_three_windows_without_days_repeat_every_day(self):
        self.path.write_text(json.dumps({
            "version": 3,
            "presets": {"Farm": {"enabled": True, "material": "Iron"}},
            "loading": {
                "startup": {"enabled": False, "name": None},
                "timed": {"enabled": True, "schedule": {
                    "default_name": "Farm", "windows": [{"name": "Farm", "start": 360, "end": 420}],
                }},
            },
        }), encoding="utf-8")
        timed = self.store.read_loading()[0].timed
        self.assertEqual(timed, TimedPreset(True, TimedSchedule("Farm", (PresetWindow("Farm", 360, 420),))))
        for day in (24, 25, 26, 27, 28, 29, 30):
            with self.subTest(day=day):
                self.assertIsNotNone(timed.schedule.occurrence_at(datetime(2026, 12, day, 6)).window)

    def test_schedule_validates_before_changing_the_saved_mode_or_windows(self):
        self.store.create("Farm", {"enabled": True, "material": "Iron"})
        self.store.set_startup(enabled=True, name="Farm")
        with self.assertRaisesRegex(ValueError, "default preset"):
            self.store.set_timed(enabled=True)
        before = self.path.read_bytes()
        early = PresetWindow("Farm", 60, 120)
        adjacent = PresetWindow("Farm", 120, 180)
        night = PresetWindow("Farm", 1380, 60)
        cases = (
            (TimedSchedule(windows=(early,)), "default"),
            (TimedSchedule("Gone"), "no longer available"),
            (TimedSchedule("Farm", (PresetWindow("Gone", 60, 120),)), "no longer available"),
            (TimedSchedule("Farm", (PresetWindow("Farm", 1440, 120),)), "24-hour"),
            (TimedSchedule("Farm", (PresetWindow("Farm", 60, 60),)), "different end"),
            (TimedSchedule("Farm", (PresetWindow("Farm", 60, 120, ()),)), "at least one valid day"),
            (TimedSchedule("Farm", (PresetWindow("Farm", 60, 120, (7,)),)), "at least one valid day"),
            (TimedSchedule("Farm", (early, early)), "overlap"),
            (TimedSchedule("Farm", (early, PresetWindow("Farm", 90, 150))), "overlap"),
            (TimedSchedule("Farm", (night, PresetWindow("Farm", 30, 90))), "overlap"),
        )
        for schedule, error in cases:
            with self.subTest(schedule=schedule), self.assertRaisesRegex(ValueError, error):
                self.store.save_schedule(schedule, expected=TimedSchedule(), enable=True)
            self.assertEqual(self.path.read_bytes(), before)
        with patch("rok_automation.storage.os.fsync", side_effect=OSError("write failed")):
            with self.assertRaisesRegex(OSError, "write failed"):
                self.store.save_schedule(TimedSchedule("Farm"), expected=TimedSchedule(), enable=True)
        self.assertEqual(self.path.read_bytes(), before)

        self.store.save_schedule(TimedSchedule("Farm", (night, adjacent, early)), expected=TimedSchedule())
        sorted_schedule = TimedSchedule("Farm", (early, adjacent, night))
        self.assertEqual(self.open_store().read_loading()[0].timed, TimedPreset(False, sorted_schedule))
        self.store.save_schedule(TimedSchedule("Farm"), expected=sorted_schedule, enable=True)
        self.assertEqual(self.store.read_loading()[0].timed, TimedPreset(True, TimedSchedule("Farm")))

    def test_weekly_schedule_allows_separate_days_and_rejects_sunday_spill_into_monday(self):
        self.store.create("Farm", {"enabled": True, "material": "Iron"})
        sunday_night = PresetWindow("Farm", 1380, 60, (6,))
        monday_early = PresetWindow("Farm", 30, 90, (0,))
        with self.assertRaisesRegex(ValueError, "overlap on Mon"):
            self.store.save_schedule(TimedSchedule("Farm", (sunday_night, monday_early)), expected=TimedSchedule())

        monday = PresetWindow("Farm", 60, 120, (0,))
        other_days = PresetWindow("Farm", 60, 120, (2, 1))
        self.store.save_schedule(TimedSchedule("Farm", (sunday_night, monday, other_days)), expected=TimedSchedule())
        persisted = self.open_store().read_loading()[0].timed.schedule
        self.assertEqual(persisted.windows, (monday, PresetWindow("Farm", 60, 120, (1, 2)), sunday_night))

    def test_stale_schedule_draft_cannot_replace_another_windows_save(self):
        self.store.create("Farm", {"enabled": True, "material": "Iron"})
        other = self.open_store()
        previous = self.store.read_loading()[0].timed.schedule
        updated = TimedSchedule("Farm", (PresetWindow("Farm", 60, 120),))
        other.save_schedule(updated, expected=previous, enable=True)
        with self.assertRaisesRegex(ValueError, "changed in another window"):
            self.store.save_schedule(TimedSchedule("Farm"), expected=previous)
        self.assertEqual(other.read_loading()[0].timed, TimedPreset(True, updated))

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

    def test_schedule_resolves_shared_boundaries_overnight_windows_and_distinct_default_gaps(self):
        morning = PresetWindow("Morning", 360, 420)
        shared_boundary = PresetWindow("Day", 420, 600)
        overnight = PresetWindow("Night", 1380, 60)
        schedule = TimedSchedule("Default", (morning, shared_boundary, overnight))
        cases = (
            (datetime(2026, 12, 24, 0, 30), "Night", datetime(2026, 12, 23, 23)),
            (datetime(2026, 12, 24, 1), "Default", datetime(2026, 12, 24, 1)),
            (datetime(2026, 12, 24, 5, 59), "Default", datetime(2026, 12, 24, 1)),
            (datetime(2026, 12, 24, 6), "Morning", datetime(2026, 12, 24, 6)),
            (datetime(2026, 12, 24, 7), "Day", datetime(2026, 12, 24, 7)),
            (datetime(2026, 12, 24, 10), "Default", datetime(2026, 12, 24, 10)),
        )
        for now, name, start in cases:
            with self.subTest(now=now):
                occurrence = schedule.occurrence_at(now)
                self.assertEqual((occurrence.name, occurrence.starts_at), (name, start))
        default_only = TimedSchedule("Default")
        self.assertEqual(default_only.occurrence_at(cases[0][0]), PresetOccurrence("Default"))
        self.assertEqual(default_only.occurrence_at(cases[-1][0]), PresetOccurrence("Default"))
        self.assertIsNone(TimedSchedule(windows=(morning,)).occurrence_at(cases[0][0]))

    def test_timed_windows_include_start_exclude_end_and_keep_the_same_day_across_midnight(self):
        overnight = PresetWindow("Night", 23 * 60 + 30, 60)
        self.assertIsNone(overnight.window_day(datetime(2026, 12, 23, 23, 29)))
        self.assertEqual(overnight.window_day(datetime(2026, 12, 23, 23, 30)), date(2026, 12, 23))
        self.assertEqual(overnight.window_day(datetime(2026, 12, 24, 0, 59)), date(2026, 12, 23))
        self.assertIsNone(overnight.window_day(datetime(2026, 12, 24, 1, 0)))

        daytime = PresetWindow("Day", 6 * 60, 7 * 60)
        self.assertEqual(daytime.window_day(datetime(2026, 12, 24, 6, 0)), date(2026, 12, 24))
        self.assertIsNone(daytime.window_day(datetime(2026, 12, 24, 7, 0)))
        self.assertIsNone(PresetWindow("Unused", 0, 0).window_day(datetime(2026, 12, 24)))

    def test_weekly_occurrences_resolve_selected_days_and_keep_the_same_default_gap(self):
        night = PresetWindow("Night", 1380, 60, (0, 6))
        schedule = TimedSchedule("Default", (night,))
        cases = (
            (datetime(2026, 12, 28, 0), PresetOccurrence("Night", datetime(2026, 12, 27, 23), night)),
            (datetime(2026, 12, 28, 1), PresetOccurrence("Default", datetime(2026, 12, 28, 1))),
            (datetime(2026, 12, 28, 23), PresetOccurrence("Night", datetime(2026, 12, 28, 23), night)),
            (datetime(2026, 12, 29, 0, 59), PresetOccurrence("Night", datetime(2026, 12, 28, 23), night)),
            (datetime(2026, 12, 29, 1), PresetOccurrence("Default", datetime(2026, 12, 29, 1))),
            (datetime(2026, 12, 30, 0, 30), PresetOccurrence("Default", datetime(2026, 12, 29, 1))),
            (datetime(2027, 1, 3, 22, 59), PresetOccurrence("Default", datetime(2026, 12, 29, 1))),
        )
        for now, expected in cases:
            with self.subTest(now=now):
                self.assertEqual(schedule.occurrence_at(now), expected)
