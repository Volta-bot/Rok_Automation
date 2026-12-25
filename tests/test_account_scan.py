import unittest
from unittest.mock import MagicMock, patch
import numpy as np

from rok_automation.automation.account_switcher import AccountSwitcher, AccountTraversal


class AccountBottomTraversalTests(unittest.TestCase):
    def test_single_active_card_with_unreadable_count_finishes_without_switching(self):
        switcher = AccountSwitcher(MagicMock(), MagicMock(), log=lambda _: None)
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        card = ('only account', (300, 225, 230, 32))
        traversal = AccountTraversal(direction=1, current_index=0, total_accounts=12)
        initialized = MagicMock()
        with patch.object(switcher, '_open_character_list'), \
             patch.object(switcher, '_capture', return_value=('frame', frame)), \
             patch.object(switcher, '_read_account_cards', return_value=[card]), \
             patch.object(switcher, '_read_starred_account_total', return_value=None), \
             patch.object(switcher, '_starred_accounts_header_bounds', return_value=(155, 136, 388, 79)), \
             patch.object(switcher, '_regular_accounts_header_bounds', return_value=(148, 343, 315, 68)), \
             patch.object(switcher, '_selected_account_bounds', return_value=card[1]), \
             patch.object(switcher, '_select_card_and_confirm_login') as select, \
             patch.object(switcher, '_scroll_all_the_way') as scroll:
            self.assertIsNone(switcher.switch_to_next(traversal, on_initialized=initialized,
                                                    resume_target=1, completed_index=0))
        self.assertEqual(traversal.total_accounts, 1)
        self.assertEqual(traversal.initial_account_name, 'only account')
        self.assertFalse(traversal.has_more_accounts())
        initialized.assert_called_once_with(0, 1, 1)
        select.assert_not_called()
        scroll.assert_not_called()

    def test_complete_section_never_scrolls_to_hide_the_selected_tick(self):
        switcher = AccountSwitcher(MagicMock(), MagicMock(), log=lambda _: None)
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        cards = [('only', (300, 225, 230, 32))]
        with patch.object(switcher, '_starred_accounts_header_bounds', return_value=(155, 136, 388, 79)), \
             patch.object(switcher, '_regular_accounts_header_bounds', return_value=(148, 343, 315, 68)), \
             patch.object(switcher, '_read_visible_page') as read:
            result = switcher._scroll_all_the_way(AccountTraversal(total_accounts=1),
                toward_list_end=True, until_check_gone=True, initial=('frame', frame, cards))
        self.assertEqual(result[0], 'frame')
        read.assert_not_called()
        switcher.game.drag.assert_not_called()

    def test_lone_card_on_partial_page_does_not_imply_single_account(self):
        for top, bottom, selected, count in ((None, (1, 343, 315, 68), (300, 225, 230, 32), None),
                                            ((155, 136, 388, 79), None, (300, 225, 230, 32), None),
                                            ((155, 136, 388, 79), (1, 343, 315, 68), None, None),
                                            ((155, 136, 388, 79), (1, 343, 315, 68), (300, 225, 230, 32), 2)):
            with self.subTest(top=top, bottom=bottom, selected=selected, count=count):
                switcher = AccountSwitcher(MagicMock(), MagicMock(), log=lambda _: None)
                traversal = AccountTraversal()
                with patch.object(switcher, '_capture', return_value=('frame', np.zeros((720, 1280, 3)))), \
                     patch.object(switcher, '_read_account_cards', return_value=[('one', (300, 225, 230, 32))]), \
                     patch.object(switcher, '_read_starred_account_total', return_value=count), \
                     patch.object(switcher, '_starred_accounts_header_bounds', return_value=top), \
                     patch.object(switcher, '_regular_accounts_header_bounds', return_value=bottom), \
                     patch.object(switcher, '_selected_account_bounds', return_value=selected):
                    switcher._read_visible_page(traversal)
                self.assertEqual(traversal.total_accounts, count)

    def test_complete_pass_from_every_start_uses_closest_end_once(self):
        for start in range(12):
            with self.subTest(start=start):
                traversal = AccountTraversal()
                visited = [start]
                current = start
                initialized = MagicMock()
                for _ in range(12):
                    if not traversal.has_more_accounts():
                        break
                    switcher = self.make_switcher(current)
                    name = switcher.switch_to_next(traversal, on_initialized=initialized)
                    if name is None:
                        break
                    current = int(name.split()[-1])
                    visited.append(current)
                direction = 1 if start <= 5 else -1
                ordered = range(12) if direction == 1 else range(11, -1, -1)
                expected = [start] + [index for index in ordered if index != start]
                self.assertEqual(visited, expected)
                self.assertFalse(traversal.has_more_accounts())
                self.assertEqual(traversal.initial_account_name, f'account {start}')
                initialized.assert_called_once_with(start, 12, direction)

    def make_switcher(self, current_index):
        switcher = AccountSwitcher(MagicMock(), MagicMock(), log=lambda _: None)
        top = np.zeros((100, 100, 3), dtype=np.uint8)
        bottom = np.ones((100, 100, 3), dtype=np.uint8)
        top_cards = [(f'account {i}', (i, 0, 1, 1)) for i in range(6)]
        bottom_cards = [(f'account {i}', (i, 0, 1, 1)) for i in range(6, 12)]
        switcher._open_character_list = MagicMock()
        def read(traversal, *, initial=None, **kwargs):
            traversal.total_accounts = 12
            if initial is None:
                return 'top', top, top_cards, current_index if current_index < 6 else None
            return 'bottom', bottom, bottom_cards, current_index - 6 if current_index >= 6 else None
        switcher._read_page_and_active_position = MagicMock(side_effect=read)
        switcher._scroll_all_the_way = MagicMock(side_effect=lambda traversal, *, toward_list_end, **kw: ('bottom', bottom, bottom_cards) if toward_list_end else ('top', top, top_cards))
        switcher._starred_accounts_header_bounds = lambda frame: (1,) if frame is top else None
        switcher._regular_accounts_header_bounds = lambda frame: (1,) if frame is bottom else None
        switcher._select_card_and_confirm_login = MagicMock()
        switcher._wait_for_game = MagicMock()
        return switcher

    def test_first_account_continues_to_second_without_scrolling(self):
        switcher = self.make_switcher(0)
        traversal = AccountTraversal()
        initialized = MagicMock()
        self.assertEqual(switcher.switch_to_next(traversal, on_initialized=initialized), 'account 1')
        initialized.assert_called_once_with(0, 12, 1)
        self.assertEqual(traversal.current_index, 1)
        switcher._scroll_all_the_way.assert_not_called()

    def test_reads_six_starred_and_short_names_before_moving_the_first_page(self):
        switcher = AccountSwitcher(MagicMock(), MagicMock(), log=lambda _: None)
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        first_name = (308, 225, 85, 22)
        detections = [
            ("[TAG]G8", first_name, 0.95),
            ("[TAG]G 8", (778, 225, 85, 22), 0.95),
            ("#1093 Kingdom", (308, 263, 150, 20), 0.95),
            ("#1093 Kingdom", (778, 263, 150, 20), 0.95),
        ]

        def read_text(_frame, region, *, upscale):
            if region[0] <= 1048 < region[0] + region[2] <= 1075:
                return [("6", (1042, 163, 13, 21), 0.99)]
            return detections

        traversal = AccountTraversal()
        initialized = MagicMock()
        with patch.object(switcher, "_open_character_list"), \
             patch.object(switcher, "_capture", return_value=("top", frame)), \
             patch.object(switcher, "_starred_accounts_header_bounds", return_value=(162, 134, 388, 79)), \
             patch.object(switcher, "_regular_accounts_header_bounds", return_value=None), \
             patch.object(switcher, "_selected_account_bounds", return_value=first_name), \
             patch.object(switcher, "_scroll_all_the_way") as scroll, \
             patch.object(switcher, "_select_card_and_confirm_login"), \
             patch.object(switcher, "_wait_for_game"), \
             patch("rok_automation.automation.account_switcher.read_text_detections", side_effect=read_text):
            self.assertEqual(switcher.switch_to_next(traversal, on_initialized=initialized), "[TAG]G 8")

        initialized.assert_called_once_with(0, 6, 1)
        self.assertEqual(traversal.current_index, 1)
        scroll.assert_not_called()

    def test_middle_near_top_selects_first_and_records_already_farmed_account(self):
        switcher = self.make_switcher(1)
        traversal = AccountTraversal()
        initialized = MagicMock()
        self.assertEqual(switcher.switch_to_next(traversal, on_initialized=initialized), 'account 0')
        initialized.assert_called_once_with(1, 12, 1)
        self.assertEqual(traversal.skipped_index, 1)
        self.assertEqual(traversal.current_index, 0)
        switcher._scroll_all_the_way.assert_not_called()

    def test_middle_near_bottom_selects_last(self):
        switcher = self.make_switcher(8)
        traversal = AccountTraversal()
        self.assertEqual(switcher.switch_to_next(traversal), 'account 11')
        self.assertEqual((traversal.direction, traversal.skipped_index), (-1, 8))

    def test_if_last_account_is_current_selects_previous(self):
        switcher = self.make_switcher(11)
        traversal = AccountTraversal()
        self.assertEqual(switcher.switch_to_next(traversal), 'account 10')
        self.assertEqual(traversal.current_index, 10)

    def test_does_not_select_last_without_reaching_bottom(self):
        switcher = self.make_switcher(1)
        switcher._regular_accounts_header_bounds = lambda frame: None
        traversal = AccountTraversal(direction=-1, current_index=1, total_accounts=12)
        with self.assertRaisesRegex(RuntimeError, 'bottom'):
            switcher.switch_to_next(traversal, resume_target=11, completed_index=1)
        switcher._select_card_and_confirm_login.assert_not_called()

    def test_resume_switches_if_last_completed_character_is_still_active(self):
        switcher = self.make_switcher(1)
        traversal = AccountTraversal(direction=-1, current_index=1, total_accounts=12,
                                     skipped_index=1, anchored_to_top=True)
        self.assertEqual(switcher.switch_to_next(traversal, resume_target=11,
                                                 completed_index=1), 'account 11')
        switcher._select_card_and_confirm_login.assert_called_once()

    def test_resume_does_not_switch_if_target_already_active(self):
        switcher = self.make_switcher(11)
        traversal = AccountTraversal(direction=-1, current_index=1, total_accounts=12,
                                     skipped_index=1, anchored_to_top=True)
        closer = MagicMock()
        closer._find_game_menu_close.return_value = (1, 1, 1, 1)
        with patch('rok_automation.automation.gmail_switcher.GmailSwitcher', return_value=closer):
            self.assertEqual(switcher.switch_to_next(traversal, resume_target=11,
                                                     completed_index=1), 'account 11')
        switcher._select_card_and_confirm_login.assert_not_called()
        closer._close_lilith_ui.assert_called_once()

    def test_resume_rejects_unexpected_active_account(self):
        switcher = self.make_switcher(3)
        traversal = AccountTraversal(direction=-1, current_index=1, total_accounts=12,
                                     skipped_index=1, anchored_to_top=True)
        with self.assertRaisesRegex(RuntimeError, 'does not match saved progress'):
            switcher.switch_to_next(traversal, resume_target=11, completed_index=1)

    def test_up_from_seventh_selects_sixth_without_scrolling_down(self):
        switcher = self.make_switcher(6)
        traversal = AccountTraversal(direction=-1, current_index=6, total_accounts=12,
                                     anchored_to_top=True)
        self.assertEqual(switcher.switch_to_next(traversal), 'account 5')
        switcher._scroll_all_the_way.assert_not_called()

    def test_down_from_sixth_scrolls_to_seventh(self):
        switcher = self.make_switcher(5)
        traversal = AccountTraversal(direction=1, current_index=5, total_accounts=12,
                                     anchored_to_top=True)
        self.assertEqual(switcher.switch_to_next(traversal), 'account 6')
        self.assertTrue(switcher._scroll_all_the_way.call_args.kwargs['toward_list_end'])

    def test_missing_check_still_scans_for_target_on_bottom_page(self):
        switcher = self.make_switcher(8)
        traversal = AccountTraversal(direction=-1, current_index=8, total_accounts=12,
                                     anchored_to_top=True)
        self.assertEqual(switcher.switch_to_next(traversal), 'account 7')
        self.assertTrue(switcher._scroll_all_the_way.call_args.kwargs['toward_list_end'])


if __name__ == '__main__':
    unittest.main()
