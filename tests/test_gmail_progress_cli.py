"""The CLI and UI must use the same Gmail progress file."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from rok_automation import __main__ as cli
from rok_automation.automation.gmail_switcher import DEFAULT_GMAIL_STATE_PATH
from rok_automation.automation.controller import FarmingController
from rok_automation.game.emulators import EmulatorInstance
from rok_automation.game.flags import city_resources_enabled


class TestGmailProgressPath(unittest.TestCase):
    def test_farming_uses_default_and_custom_progress_paths(self):
        cases = [([], DEFAULT_GMAIL_STATE_PATH), (["--gmail-state", "custom.json"], Path("custom.json"))]
        for extra, expected in cases:
            with self.subTest(path=expected), patch.object(sys, "argv", ["rok_automation", "--farm", *extra]), patch.object(cli, "_build_game", return_value=MagicMock()), patch.object(cli, "clear_paused"), patch.object(cli, "FarmingController") as controller:
                controller.return_value.run.return_value.last_error = None
                self.assertEqual(cli.main(), 0)
                self.assertEqual(controller.call_args.kwargs["gmail_state_path"], expected)

    def test_worker_uses_state_for_resolved_guest_and_respects_overrides(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        base = root / "state"
        custom = root / "custom"
        for index, directory, overrides, extra in (
            (0, base, {}, []),
            (2, base / "instances" / "2", {}, []),
            (2, custom, {"ROK_STATE_DIR": str(custom), "ROK_SESSION_SUMMARY_PATH": str(root / "report.json")},
             ["--gmail-state", str(root / "gmail.json")]),
        ):
            directory.mkdir(parents=True, exist_ok=True)
            pause = directory / "pause.flag"
            pause.touch()
            (directory / "city_resources.flag").touch()
            instance = EmulatorInstance(index, "MuMu", running=True)

            def inspect(controller):
                self.assertEqual(controller.signed_in_accounts.path, directory / "signed_in_gmail_accounts.json")
                self.assertEqual(controller.gmail_state_path, root / "gmail.json" if extra else directory / "gmail_rotation.json")
                self.assertEqual(controller.session_summary_path,
                                 Path(overrides.get("ROK_SESSION_SUMMARY_PATH", directory / "session_summary.json")))
                self.assertTrue(city_resources_enabled())
                return controller.context

            with self.subTest(directory=directory), patch.dict(os.environ, overrides, clear=True), \
                 patch.object(sys, "argv", ["rok_automation", "--farm", *extra]), \
                 patch("rok_automation.runtime.data_root", return_value=root), \
                 patch.object(cli, "resolve_native_target", return_value=(MagicMock(), instance, None)), \
                 patch.object(cli, "open_native_interface", return_value=MagicMock(instance=instance)) as connect, \
                 patch.object(FarmingController, "run", autospec=True, side_effect=inspect):
                self.assertEqual(cli.main(), 0)
                self.assertEqual(connect.call_args.kwargs["pause_flag_path"], pause)
                self.assertFalse(pause.exists())
