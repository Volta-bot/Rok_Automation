import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from rok_automation.automation.account_switcher import AccountSwitcher
from rok_automation.automation.context import FarmContext
from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import (
    GmailIdentity,
    GmailRotation,
    GmailSwitchResult,
    first_character_gmail_state_path,
)


class FirstStarredCharacterTests(unittest.TestCase):
    def test_selects_the_first_character_only_when_needed(self):
        screenshot = Path("characters.png")
        top = SimpleNamespace(shape=(250, 250))
        below_top = object()
        first = (20, 90, 80, 30)
        cards = [("First", first), ("Second", (20, 140, 80, 30))]
        for active_position in (0, 1, None):
            with self.subTest(active_position=active_position):
                switcher = AccountSwitcher(Mock(), Mock(), log=Mock())
                page = (screenshot, top, cards)
                switcher._open_character_list = Mock()
                switcher._read_visible_page = Mock(return_value=(screenshot, below_top, cards))
                switcher._starred_accounts_header_bounds = Mock(
                    side_effect=lambda frame: (20, 60, 90, 20) if frame is top else None,
                )
                switcher._scroll_all_the_way = Mock(return_value=page)
                switcher._read_page_and_active_position = Mock(return_value=(*page, active_position))
                switcher._close_character_list = Mock()
                switcher._select_card_and_confirm_login = Mock()
                switcher._wait_for_game = Mock()

                self.assertEqual(switcher.select_first_starred(), "First")

                self.assertFalse(switcher._scroll_all_the_way.call_args.kwargs["toward_list_end"])
                if active_position == 0:
                    switcher._close_character_list.assert_called_once_with(screenshot, top)
                    switcher._select_card_and_confirm_login.assert_not_called()
                    switcher._wait_for_game.assert_not_called()
                else:
                    switcher._close_character_list.assert_not_called()
                    selection = switcher._select_card_and_confirm_login.call_args.kwargs
                    self.assertEqual(selection["target_index"], 0)
                    self.assertEqual(selection["initial_bounds"], first)
                    switcher._wait_for_game.assert_called_once_with("First")

    def test_unverified_top_left_slot_cannot_select_a_character(self):
        for header, bounds in (
            (None, (20, 90, 80, 30)),
            ((20, 60, 90, 20), (150, 90, 80, 30)),
            ((20, 60, 90, 20), (20, 140, 80, 30)),
        ):
            with self.subTest(header=header, bounds=bounds):
                frame = SimpleNamespace(shape=(250, 250))
                page = (Path("characters.png"), frame, [("Unknown position", bounds)])
                switcher = AccountSwitcher(Mock(), Mock(), log=Mock())
                switcher._open_character_list = Mock()
                switcher._read_visible_page = Mock(return_value=page)
                switcher._scroll_all_the_way = Mock(return_value=page)
                switcher._read_page_and_active_position = Mock(return_value=(*page, 0))
                switcher._starred_accounts_header_bounds = Mock(return_value=header)
                switcher._select_card_and_confirm_login = Mock()

                with self.assertRaisesRegex(RuntimeError, "Could not verify the first starred"):
                    switcher.select_first_starred()
                switcher._select_card_and_confirm_login.assert_not_called()


class FarmingRotationScopeTests(unittest.TestCase):
    def test_worker_farms_the_characters_in_each_scope(self):
        first = GmailIdentity(email="first@example.com")
        second = GmailIdentity(email="second@example.com")
        for gmail, rok, expected in (
            (True, True, [None, "Other", None, "Other"]),
            (True, False, ["First", "First"]),
            (False, True, [None, "Other"]),
            (False, False, [None]),
        ):
            with self.subTest(gmail=gmail, rok=rok), tempfile.TemporaryDirectory() as folder:
                controller = FarmingController(
                    Mock(), detector=Mock(), log=Mock(),
                    switch_gmail=gmail, switch_rok_accounts=rok,
                    gmail_state_path=Path(folder) / "gmail.json",
                    signed_in_accounts_path=None,
                    session_summary_path=Path(folder) / "summary.json",
                )
                switcher = MagicMock()
                switcher._register_current.side_effect = GmailRotation.mark_farmed
                switcher.switch_to_next.side_effect = (
                    [GmailSwitchResult(first, False), GmailSwitchResult(second, False), GmailSwitchResult(first, True)]
                    if gmail else [GmailSwitchResult(first, False), GmailSwitchResult(first, False)]
                )

                def next_character(traversal, *, on_initialized):
                    on_initialized(0, 2, 1)
                    traversal.direction = 1
                    traversal.current_index = 1
                    traversal.total_accounts = 2
                    return "Other"

                with patch("rok_automation.automation.controller.GmailSwitcher", return_value=switcher), \
                     patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                     patch.object(controller, "_check_skip_request"), \
                     patch.object(controller, "_run_one_account", side_effect=lambda **_: controller.context) as farm:
                    characters.return_value.switch_to_next.side_effect = next_character
                    characters.return_value.select_first_starred.return_value = "First"
                    result = controller.run()

                self.assertIsNone(result.last_error)
                self.assertEqual([call.kwargs["expected_account_name"] for call in farm.call_args_list], expected)
                self.assertEqual(characters.return_value.switch_to_next.call_count, (2 if gmail else 1) if rok else 0)
                self.assertEqual(characters.return_value.select_first_starred.call_count, 2 if gmail and not rok else 0)
                self.assertEqual(switcher.switch_to_next.call_count, 3 if gmail else 2 if rok else 0)

    def test_gmail_only_resume_uses_its_own_completed_gmails(self):
        first = GmailIdentity(email="first@example.com")
        second = GmailIdentity(email="second@example.com")
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "gmail.json"
            full_rotation = GmailRotation.load(state)
            full_rotation.mark_farmed(second)
            full_rotation.set_character_progress(second, 2, 4, 1)
            first_only_state = first_character_gmail_state_path(state)
            GmailRotation.load(first_only_state).mark_farmed(first)
            controller = FarmingController(
                Mock(), detector=Mock(), log=Mock(), switch_rok_accounts=False,
                gmail_state_path=state, signed_in_accounts_path=None,
                session_summary_path=Path(folder) / "summary.json",
            )
            with patch("rok_automation.automation.controller.GmailSwitcher") as gmail, \
                 patch("rok_automation.automation.controller.AccountSwitcher") as characters, \
                 patch.object(controller, "_check_skip_request"), \
                 patch.object(controller, "_run_one_account", return_value=FarmContext()) as farm:
                gmail.return_value._register_current.side_effect = GmailRotation.mark_farmed
                switches = iter([
                    GmailSwitchResult(first, False), GmailSwitchResult(second, False), GmailSwitchResult(first, True),
                ])

                def switch(_, *, observe_only=False, keep_settings_open=False, **kwargs):
                    if observe_only:
                        self.assertFalse(keep_settings_open(first))
                        self.assertTrue(keep_settings_open(second))
                    else:
                        self.assertFalse(keep_settings_open)
                    return next(switches)

                gmail.return_value.switch_to_next.side_effect = switch
                characters.return_value.select_first_starred.return_value = "First"
                controller.run()

            farm.assert_called_once_with(expected_account_name="First")
            characters.return_value.select_first_starred.assert_called_once_with()
            self.assertEqual(GmailRotation.load(state).farmed, [second])
            self.assertEqual(GmailRotation.load(state).get_character_progress(second)["index"], 2)
            self.assertEqual(GmailRotation.load(first_only_state).farmed, [])
