import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import numpy as np
import cv2

from rok_automation.__main__ import main
from rok_automation.automation.alliance_resource import (
    AllianceResourceFarmer, MIN_REMAINING, preset_error, remaining_resources,
)
from rok_automation.automation.controller import FarmingController, FarmingError
from rok_automation.logic.resource_selector import Resource
from rok_automation.vision.alliance_resource import read_alliance_tag, resource_center_is_building
from rok_automation.vision.screen import (
    FARMING_SCREEN_STATES, ScreenDetection, ScreenDetector, ScreenState, TemplateHit,
)


class AllianceResourceTests(unittest.TestCase):
    def runner(self, state_path=None):
        runner = AllianceResourceFarmer(MagicMock(), MagicMock(), log=lambda _: None, state_path=state_path)
        runner.frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        runner.shot = 'frame'
        runner.words = []
        return runner

    def test_remaining_amount_requires_label_and_strict_threshold(self):
        for text, expected in [('Còn: 66.397.797', 66397797), ('Còn: 50,000,000', MIN_REMAINING),
                               ('Kho Dự Trữ 66.351.255', 66351255), ('Lính thu gom: 12', None),
                               ('Còn: unreadable', None)]:
            self.assertEqual(remaining_resources(text), expected)

    def test_error_text_including_actual_screenshot_ocr(self):
        self.assertTrue(preset_error('Không thể tải trang bị này; chỉ huy chính không ở trong thành phố'))
        self.assertTrue(preset_error('Không th ti thanh trang bnày; chi huy chính không trong thành phố.'))
        self.assertFalse(preset_error('Quân mới Hành Quân'))

    def test_navigation_accepts_actual_screenshot_ocr_labels(self):
        runner = self.runner()
        runner.words = [('Lãnh th', (760, 464, 86, 27), 1)]
        self.assertIsNotNone(runner._text('lanh tho', 'lanh th', area=(.4, .45, .85, .75)))
        runner.words = [('Chm đ gia nhp', (243, 354, 192, 31), 1)]
        self.assertIsNotNone(runner._text('cham de gia nhap', 'chm d gia nhp'))

    def test_runtime_flag_can_enable_and_disable_feature(self):
        from rok_automation.game.flags import alliance_resource_enabled, set_alliance_resource

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'alliance_resource.flag'
            self.assertFalse(alliance_resource_enabled(path))
            set_alliance_resource(True, path)
            self.assertTrue(alliance_resource_enabled(path))
            set_alliance_resource(False, path)
            self.assertFalse(alliance_resource_enabled(path))

    def test_alliance_tag_is_read_from_the_menu_summary_panel(self):
        runner = self.runner()
        with patch('rok_automation.vision.alliance_resource.read_text_detections') as ocr:
            tag_line = ('［93de］Dragon Eggs', (165, 455, 230, 27), .99)
            ocr.return_value = [tag_line, ('Thủ lĩnh: [OTHER] Name', (165, 530, 210, 25), .98)]
            self.assertEqual(read_alliance_tag(runner.frame), '93DE')
            ocr.assert_called_once_with(runner.frame, (51, 418, 448, 108))
            ocr.return_value = [tag_line, ('[OTHER] Name', (165, 485, 210, 25), .98)]
            self.assertIsNone(read_alliance_tag(runner.frame))
            ocr.return_value = [('93DE Dragon Eggs', tag_line[1], .99)]
            self.assertIsNone(read_alliance_tag(runner.frame))

    def construction_frame(self):
        template = Path(__file__).resolve().parents[1] / 'templates' / 'alliance' / 'resource_construction.png'
        marker = cv2.resize(cv2.imread(str(template)), (144, 31))
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[445:476, 200:344] = marker
        return frame

    def test_construction_marker_is_recognized_without_coordinate_or_status_ocr(self):
        runner = self.runner()
        runner.frame = self.construction_frame()
        node, bounds = runner._node()
        self.assertTrue(node['building'])
        self.assertIsNone(bounds)
        for start, stop in ((200, 300), (310, 344)):
            with self.subTest(hidden_columns=(start, stop)):
                frame = runner.frame.copy()
                frame[445:476, start:stop] = 0
                self.assertFalse(resource_center_is_building(frame))

    def test_card_resources_are_associated_with_their_coordinates(self):
        runner = self.runner()
        runner.words = [('X:893 Y:773', (190, 490, 100, 20), .99),
                        ('Độ bền: 100%', (170, 540, 140, 20), .99),
                        ('X:894 Y:768', (710, 550, 100, 20), .99),
                        ('Đang thu gom', (710, 570, 100, 20), .99),
                        ('Còn: 66.397.797', (690, 598, 140, 20), .99)]
        node, bounds = runner._node()
        self.assertEqual(node['remaining'], 66397797)
        self.assertEqual(node['coordinates'], [894, 768])
        runner.words[3] = ('Xây dựng', (710, 570, 100, 20), .99)
        self.assertTrue(runner._node()[0]['building'])

    def setup_flow(self, runner, *, remaining=66397797, building=False):
        runner._capture = MagicMock()
        read_tag = self.enterContext(patch('rok_automation.automation.alliance_resource.read_alliance_tag',
                                           return_value='93DE'))
        runner._press_text = MagicMock(return_value=True)
        runner._press_once = MagicMock(return_value=True)
        runner._text = MagicMock(return_value=(10, 10, 20, 20))
        runner._node = MagicMock(return_value=({'coordinates': [894, 768], 'remaining': remaining,
                                               'building': building}, (10, 10, 20, 20)))
        runner._template = MagicMock(return_value=(1200, 250, 30, 30))
        runner._match_preset_icon = MagicMock(return_value=(1200, 250, 30, 30))
        runner._close_to_world = MagicMock()
        runner._click = MagicMock()
        runner.detector.detect.return_value = ScreenDetection(ScreenState.WORLD_MAP, 1, 'map')
        runner._verified_action = MagicMock(return_value=True)
        runner._load_preset = MagicMock(side_effect=lambda: not preset_error(' '.join(t for t, _, _ in runner.words)))
        runner._dispatch_bounds = MagicMock(return_value=(800, 600, 200, 60))
        runner._world_visible = lambda: runner.detector.detect.return_value.state is ScreenState.WORLD_MAP
        return read_tag

    def test_threshold_construction_and_error_never_march_and_always_close(self):
        for remaining, building, error in [(50000000, False, False), (49999999, False, False),
                                            (66000000, True, False), (66000000, False, True)]:
            runner = self.runner()
            self.setup_flow(runner, remaining=remaining, building=building)
            if error:
                runner.words = [('Không thể tải trang bị này', (0, 0, 100, 20), 1)]
            self.assertEqual(runner.run('name'), 0)
            self.assertFalse(runner.march_attempted)
            runner._close_to_world.assert_called_once()

    def test_exactly_one_march_attempt_even_when_confirmation_times_out(self):
        for confirmed in (True, False):
            runner = self.runner()
            self.setup_flow(runner)
            if not confirmed:
                runner.detector.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0, 'slow')
            self.assertEqual(runner.run('name'), int(confirmed))
            self.assertTrue(runner.march_attempted)
            # Navigation/preset verification is mocked here; final dispatch is not.
            self.assertEqual(runner._click.call_count, 1)

    def test_disk_cache_is_reused_only_after_verifying_current_alliance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'alliance_nodes.json'
            runner = self.runner(path)
            runner._save('93DE', {'coordinates': [894, 768], 'remaining': 49000000, 'building': False})
            restored = self.runner(path)
            read_tag = self.setup_flow(restored)
            read_tag.side_effect = lambda frame: '93DE' if restored._press_text.called else None
            self.assertEqual(restored.run('another account'), 0)
            read_tag.assert_called_once_with(restored.frame)
            restored._press_text.assert_called_once_with('lien minh', area=ANY, expected=ANY)
            self.assertEqual(json.loads(path.read_text())['93DE']['remaining'], 49000000)

    def test_unreadable_tag_checks_current_node_without_sharing_alliance_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'alliance_nodes.json'
            self.runner(path)._save('93DE', {'coordinates': [12, 34], 'remaining': 49000000, 'building': False})
            original_cache = path.read_bytes()
            for remaining, building, expected in ((MIN_REMAINING + 1, False, 1),
                                                  (MIN_REMAINING, False, 0),
                                                  (MIN_REMAINING + 1, True, 0)):
                with self.subTest(remaining=remaining, building=building):
                    runner = self.runner(path)
                    self.setup_flow(runner, remaining=remaining, building=building).return_value = None
                    self.assertEqual(runner.run('name'), expected)
                    runner._node.assert_called_once_with(None)
                    self.assertEqual(runner._click.call_count, expected)
                    self.assertEqual(path.read_bytes(), original_cache)

    def test_zero_nodes_with_unreadable_tag_skips_without_saving(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'alliance_nodes.json'
            runner = self.runner(path)
            self.setup_flow(runner).return_value = None
            runner.words = [('Trung Tâm Tài Nguyên Liên Minh', (162, 28, 348, 31), .99),
                            ('0/4', (920, 29, 42, 31), .99)]
            self.assertEqual(runner.run('name'), 0)
            self.assertFalse(path.exists())
            runner._click.assert_not_called()
            runner._node.assert_not_called()

    def test_unavailable_node_is_shared_for_the_run_and_rechecked_after_restart(self):
        for remaining, building in ((MIN_REMAINING, False), (MIN_REMAINING + 1, True)):
            with self.subTest(remaining=remaining, building=building), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'alliance_nodes.json'
                first = self.runner(path)
                self.setup_flow(first, remaining=remaining)
                if building:
                    del first._node
                    first.frame = self.construction_frame()
                with patch('rok_automation.automation.alliance_resource.time.time', return_value=1000):
                    self.assertEqual(first.run('first character'), 0)
                    first._click.assert_not_called()
                self.assertEqual(json.loads(path.read_text())['93DE']['building'], building)

                later = self.runner(path)
                self.setup_flow(later)
                with patch('rok_automation.automation.alliance_resource.time.time', return_value=1001):
                    self.assertEqual(later.run('second character'), 0)
                    later._node.assert_not_called()
                    later._press_text.assert_called_once_with('lien minh', area=ANY, expected=ANY)
                    with patch('rok_automation.automation.alliance_resource._ALLIANCE_CHECK_SESSION', 'next worker'):
                        self.assertEqual(later.run('second character'), 1)

    def test_zero_node_counter_is_associated_with_resource_center_header(self):
        runner = self.runner()
        runner.words = [('Tòa nhà lãnh thổ', (100, 200, 300, 30), .99),
                        ('0/4', (900, 200, 42, 30), .99),
                        ('Trung Tâm Tài Nguyên Liên Minh', (162, 400, 348, 31), .99),
                        ('1/4', (920, 401, 42, 31), .99)]
        self.assertEqual(runner._resource_center_count(), 1)
        runner.words[-1] = ('0/4', (920, 401, 42, 31), .99)
        self.assertEqual(runner._resource_center_count(), 0)
        runner.words.pop()
        self.assertIsNone(runner._resource_center_count())

    def test_zero_nodes_saved_by_alliance_and_rechecked_in_a_new_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'alliance_nodes.json'
            runner = self.runner(path)
            self.setup_flow(runner)
            runner.words = [('Trung Tâm Tài Nguyên Liên Minh', (162, 28, 348, 31), .99),
                            ('0/4', (920, 29, 42, 31), .99)]
            self.assertEqual(runner.run('first character'), 0)
            runner._node.assert_not_called()
            runner.game.drag.assert_not_called()
            runner._load_preset.assert_not_called()
            runner._close_to_world.assert_called_once()
            saved = json.loads(path.read_text())
            self.assertEqual(saved['93DE']['node_count'], 0)
            saved['93DE']['checked_at'] = 0
            path.write_text(json.dumps(saved))
            next_runner = self.runner(path)
            read_tag = self.setup_flow(next_runner)
            self.assertEqual(next_runner.run('second character'), 0)
            read_tag.assert_called_once_with(next_runner.frame)
            next_runner._press_text.assert_called_once_with('lien minh', area=ANY, expected=ANY)
            # A different alliance does not inherit this absence result.
            other = self.runner(path)
            self.setup_flow(other, remaining=49000000).return_value = 'OTHER'
            other.run('different alliance character')
            self.assertEqual(other._press_text.call_args.args[:2], ('lanh tho', 'lanh th'))

            with patch('rok_automation.automation.alliance_resource._ALLIANCE_CHECK_SESSION', 'next worker'):
                restarted = self.runner(path)
                self.setup_flow(restarted)
                self.assertEqual(restarted.run('first character'), 1)

    def test_node_search_stops_at_zero_counter_without_scroll_retries(self):
        from rok_automation.automation.alliance_resource import _AllianceHasNoNode

        runner = self.runner()
        runner._capture = MagicMock()
        runner._node = MagicMock()
        runner.words = [('Trung Tâm Tài Nguyên Liên Minh 0/4', (100, 300, 900, 35), .99)]
        with self.assertRaises(_AllianceHasNoNode):
            runner._find_alliance_node()
        runner._node.assert_not_called()
        runner.game.drag.assert_not_called()

    def test_unexpected_read_failure_skips_feature(self):
        runner = self.runner()
        runner._capture = MagicMock(side_effect=RuntimeError('OCR failed'))
        runner._close_to_world = MagicMock()
        self.assertEqual(runner.run('name'), 0)
        runner._close_to_world.assert_called_once()

    def test_read_failure_logs_start_reason_and_completion(self):
        logs = []
        runner = AllianceResourceFarmer(MagicMock(), MagicMock(), log=logs.append, state_path=None)
        runner._capture = MagicMock(side_effect=RuntimeError('OCR failed'))
        runner._close_to_world = MagicMock()
        self.assertEqual(runner.run('current character'), 0)
        self.assertTrue(all(line.startswith('[Alliance]') for line in logs))
        self.assertIn('Starting alliance resource check for current character', logs[0])
        self.assertTrue(any('OCR failed' in line for line in logs))
        self.assertIn('Alliance resource check finished', logs[-1])

    def test_missing_navigation_button_is_logged(self):
        runner = self.runner()
        runner.detector.locate_template.return_value = None
        logs = []
        runner.log = logs.append
        runner._capture = MagicMock()
        self.assertFalse(runner._press_text('lien minh'))
        self.assertEqual(logs[0], 'Looking for lien minh')
        self.assertIn('Could not find lien minh', logs[-1])

    def test_alliance_button_uses_shield_instead_of_merged_menu_label(self):
        runner = self.runner()
        runner.words = [('Đạo Cụ Liên Minh', (790, 690, 200, 25), .99)]
        runner._capture = MagicMock()
        runner._alliance_menu_button = MagicMock(return_value=(909, 650, 38, 40))
        self.assertTrue(runner._press_text('lien minh'))
        runner.game.click.assert_called_once_with((909, 650, 38, 40), 'frame')

    def test_alliance_shield_matches_real_menu_at_different_resolutions(self):
        fixture = Path(__file__).parent / 'fixtures' / 'alliance_world_menu.png'
        original = cv2.imread(str(fixture))
        for width, height in ((1280, 720), (1907, 1077)):
            with self.subTest(size=(width, height)):
                runner = self.runner()
                runner.frame = cv2.resize(original, (width, height))
                runner.words = [('Đạo Cụ Liên Minh', (790, 690, 200, 25), .99)]
                bounds = runner._alliance_menu_button()
                self.assertIsNotNone(bounds)
                x, y, w, h = bounds
                self.assertLess(abs((x + w / 2) / width - .727), .01)
                self.assertLess(abs((y + h / 2) / height - .935), .01)
                self.assertGreater(w, width * .02)

    def test_tiny_unrelated_shield_match_is_not_accepted(self):
        runner = self.runner()
        template = cv2.imread(str(Path(__file__).resolve().parents[1] / 'templates' / 'alliance' / 'menu_shield.png'))
        runner.frame[665:679, 1087:1100] = cv2.resize(template, (13, 14))
        self.assertIsNone(runner._alliance_menu_button())

    def test_alliance_label_fallback_rejects_merged_labels(self):
        runner = self.runner()
        runner.words = [('Đạo Cụ Liên Minh', (790, 690, 200, 25), .99)]
        self.assertIsNone(runner._alliance_label_icon_bounds())
        runner.words = [('Liên Minh', (883, 692, 90, 24), .99)]
        bounds = runner._alliance_label_icon_bounds()
        self.assertEqual(bounds[0] + bounds[2] / 2, 928)
        self.assertLess(bounds[1], 692)

    def test_territory_click_targets_red_flag(self):
        runner = self.runner()
        runner._capture = MagicMock()
        runner._template = MagicMock(return_value=(800, 380, 40, 50))
        self.assertTrue(runner._press_text('lanh tho', 'lanh th'))
        runner._template.assert_called_once_with('territory_flag')
        runner.game.click.assert_called_once_with((800, 380, 40, 50), 'frame')

    def test_preset_one_waits_for_delayed_control(self):
        runner = self.runner()
        runner._capture = MagicMock()
        runner._match_preset_icon = MagicMock(side_effect=[None, (1200, 250, 30, 30)])
        with patch('rok_automation.automation.alliance_resource.read_text_detections', return_value=[]):
            self.assertEqual(runner._preset_one_bounds(), (1200, 250, 30, 30))
        self.assertEqual(runner._capture.call_count, 2)

    def test_new_troops_uses_existing_blue_button_template(self):
        runner = self.runner()
        runner._capture = MagicMock()
        runner.detector.detect.return_value = ScreenDetection(
            ScreenState.NEW_TROOPS_PROMPT, 0.95, "new troops button", (900, 100, 200, 80),
        )
        self.assertTrue(runner._press_text('quan moi', 'quan mi'))
        runner.game.click.assert_called_once_with((900, 100, 200, 80), 'frame')
        self.assertEqual(runner.detector.detect.call_args.kwargs["candidate_states"],
                         {ScreenState.NEW_TROOPS_PROMPT})

    def test_new_troops_uses_shared_screen_reader_and_ignores_instruction_text(self):
        runner = self.runner()
        runner.frame = np.zeros((1077, 1913, 3), dtype=np.uint8)
        runner.detector.detect.return_value = ScreenDetection(ScreenState.UNKNOWN, 0, "no button")
        runner.words = [('Tập hợp quân mới từ', (1388, 77, 245, 37), .99),
                        ('thành phố của bạn', (1389, 111, 222, 35), .99),
                        ('Quân mi', (1397, 179, 228, 73), .95)]
        self.assertIsNone(runner._new_troops_bounds())
        runner.detector.detect.reset_mock()
        runner.detector.detect.return_value = ScreenDetection(
            ScreenState.NEW_TROOPS_PROMPT, .99, 'new_troops_button', bounds=(1350, 154, 325, 130))
        self.assertEqual(runner._new_troops_bounds(), (1350, 154, 325, 130))
        runner.detector.detect.assert_called_once_with(
            'frame', candidate_states={ScreenState.NEW_TROOPS_PROMPT},
            read_account=False, resource_details=frozenset(),
        )

    def test_normal_and_alliance_detect_same_deployment_button_in_saved_capture(self):
        fixture = Path(__file__).parent / 'fixtures' / 'alliance_deployment_inset.png'
        detector = ScreenDetector()
        detection = detector.detect(
            fixture, candidate_states=FARMING_SCREEN_STATES, expected_states=(ScreenState.TROOP_COMPOSITION,),
            read_account=False, resource_details=frozenset(),
        )
        runner = AllianceResourceFarmer(MagicMock(), detector, state_path=None)
        runner.shot = fixture
        self.assertEqual(detection.state, ScreenState.TROOP_COMPOSITION)
        self.assertEqual(runner._dispatch_bounds(ScreenState.TROOP_COMPOSITION), detection.bounds)
        self.assertIsNone(runner._dispatch_bounds(ScreenState.NEW_TROOPS_PROMPT))

    def test_alliance_gather_variant_is_shared_and_clicks_visible_button(self):
        fixture = Path(__file__).parent / 'fixtures' / 'alliance_gather_popup.png'
        detector = ScreenDetector()
        detection = detector.detect(
            fixture, candidate_states=FARMING_SCREEN_STATES, expected_states=(ScreenState.RESOURCE_FOUND,),
            read_account=False, resource_details=frozenset(),
        )
        self.assertEqual(detection.state, ScreenState.RESOURCE_FOUND)
        self.assertGreater(detection.confidence, .95)
        runner = AllianceResourceFarmer(MagicMock(), detector, state_path=None, log=lambda _: None)
        runner.shot = fixture
        runner.frame = cv2.imread(str(fixture))
        runner._capture = MagicMock()
        self.assertFalse(runner._world_visible())
        # An already open popup must stop the node-selection retry loop.
        select_node = MagicMock()
        self.assertTrue(runner._verified_action('select node', select_node,
                                               lambda: bool(runner._dispatch_bounds(ScreenState.RESOURCE_FOUND))))
        select_node.assert_not_called()
        # The next action clicks the actual shared-detector button bounds.
        self.assertTrue(runner._press_dispatch(ScreenState.RESOURCE_FOUND,
                                              expected=lambda: runner.game.click.called))
        runner.game.click.assert_called_once_with(detection.bounds, fixture)

    def test_ambiguous_shared_button_requires_ocr_confirmation(self):
        detector = ScreenDetector()
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        candidates = {ScreenState.RESOURCE_FOUND, ScreenState.NEW_TROOPS_PROMPT}
        for labels, state in (([], ScreenState.UNKNOWN), (["Quân mới"], ScreenState.NEW_TROOPS_PROMPT)):
            with self.subTest(labels=labels), \
                 patch("rok_automation.vision.screen.load_gray_frame", return_value=frame[:, :, 0]), \
                 patch("rok_automation.vision.screen.load_color_frame", return_value=frame), \
                 patch("rok_automation.vision.screen.read_text_region", return_value=labels) as ocr, \
                 patch.object(detector, "_locate_in_frame", side_effect=[
                     TemplateHit(.81, (1, 2, 30, 40)), TemplateHit(.80, (1, 2, 30, 40)),
                 ]):
                self.assertEqual(detector.detect(
                    'frame', candidate_states=candidates, resource_details=frozenset(),
                ).state, state)
                ocr.assert_called_once()

    def test_preset_fallback_selects_one_and_rejects_two(self):
        runner = self.runner()
        runner._capture = MagicMock()
        runner._template = MagicMock(return_value=None)
        words = [('2', (1200, 310, 20, 25), .99), ('1', (1200, 250, 20, 25), .99)]
        with patch('rok_automation.automation.alliance_resource.read_text_detections', return_value=words):
            self.assertEqual(runner._preset_one_bounds(), (1206, 258, 8, 8))

    def test_visual_preset_match_distinguishes_one_from_two_at_different_sizes(self):
        templates = Path(__file__).resolve().parents[1] / 'templates' / 'alliance'
        one = cv2.imread(str(templates / 'preset_1_button.png'))
        two = cv2.imread(str(templates / 'preset_2_button.png'))
        for width, height in ((35, 35), (35, 30), (42, 42)):
            with self.subTest(size=(width, height)):
                runner = self.runner()
                runner.frame[300:300 + height, 1200:1200 + width] = cv2.resize(two, (width, height), interpolation=cv2.INTER_AREA)
                self.assertIsNone(runner._match_preset_icon())
                runner.frame[220:220 + height, 1200:1200 + width] = cv2.resize(one, (width, height), interpolation=cv2.INTER_AREA)
                bounds = runner._match_preset_icon()
                self.assertIsNotNone(bounds)
                self.assertLess(abs(bounds[0] - 1200), 3)
                self.assertLess(abs(bounds[1] - 220), 3)

    def test_preset_detected_in_actual_inset_game_capture(self):
        runner = self.runner()
        fixture = Path(__file__).parent / 'fixtures' / 'alliance_deployment_inset.png'
        runner.frame = cv2.imread(str(fixture))
        self.assertIsNotNone(runner.frame)
        bounds = runner._match_preset_icon()
        self.assertIsNotNone(bounds)
        x, y, w, h = bounds
        self.assertLess(abs(x + w / 2 - 1104), 3)
        self.assertLess(abs(y + h / 2 - 261), 3)
        # Retain preset #2 while hiding #1: the wider search must not select #2.
        runner.frame[y-3:y+h+3, x-3:x+w+3] = (70, 55, 0)
        self.assertIsNone(runner._match_preset_icon())

    def test_action_retries_missed_clicks_until_fifth_attempt_is_verified(self):
        runner = self.runner()
        runner._capture = MagicMock()
        find = MagicMock(return_value=(100, 100, 20, 20))
        self.assertTrue(runner._verified_action('open menu', find,
                                               lambda: runner.game.click.call_count == 5))
        self.assertEqual(runner.game.click.call_count, 5)
        self.assertEqual(find.call_count, 5)

    def test_action_does_not_succeed_just_because_it_clicked(self):
        runner = self.runner()
        runner._capture = MagicMock()
        self.assertFalse(runner._verified_action('open menu', lambda: (100, 100, 20, 20), lambda: False))
        self.assertEqual(runner.game.click.call_count, 5)

    def test_missing_button_is_searched_five_times(self):
        runner = self.runner()
        runner._capture = MagicMock()
        find = MagicMock(return_value=None)
        self.assertFalse(runner._verified_action('open menu', find, lambda: False))
        self.assertEqual(find.call_count, 5)
        runner.game.click.assert_not_called()

    def test_delayed_transition_is_polled_before_clicking_again(self):
        runner = self.runner()
        runner._capture = MagicMock()
        verified = MagicMock(side_effect=[False, False, True])
        self.assertTrue(runner._verified_action('open menu', lambda: (100, 100, 20, 20), verified))
        self.assertEqual(runner.game.click.call_count, 1)
        self.assertEqual(runner._capture.call_count, 3)

    def test_already_open_menu_is_verified_without_clicking(self):
        runner = self.runner()
        runner._capture = MagicMock()
        self.assertTrue(runner._verified_action('open menu', lambda: (100, 100, 20, 20), lambda: True))
        runner.game.click.assert_not_called()

    def test_preset_must_change_commanders_or_troop_settings(self):
        for changed in (True, False):
            with self.subTest(changed=changed):
                runner = self.runner()
                runner._capture = MagicMock()
                runner._preset_one_bounds = MagicMock(return_value=(1200, 250, 30, 30))
                runner.detector.detect.return_value = ScreenDetection(
                    ScreenState.TROOP_COMPOSITION, 0.95, "march button", (800, 600, 200, 60),
                )
                runner._deployment_signature = MagicMock(side_effect=[('old',), ('new',)] if changed else None,
                                                         return_value=('old',))
                self.assertEqual(runner._load_preset(), changed)
                self.assertEqual(runner.game.click.call_count, 1 if changed else 5)

    def test_preset_error_aborts_verification_without_marching(self):
        runner = self.runner()
        runner._capture = MagicMock()
        runner.words = [('Không thể tải trang bị này', (0, 0, 100, 20), .99)]
        with self.assertRaisesRegex(RuntimeError, 'outside the city'):
            runner._load_preset()
        runner.game.click.assert_not_called()

    def test_claim_and_resource_header_click_only_once(self):
        for label in ('nhan', 'trung tam tai nguyen'):
            with self.subTest(label=label):
                runner = self.runner()
                runner._capture = MagicMock()
                runner._text = MagicMock(return_value=(100, 100, 20, 20))
                self.assertTrue(runner._press_once(label))
                runner.game.click.assert_called_once()
                runner._text.assert_called_once()

    def test_missing_single_click_button_is_rescanned_without_clicking(self):
        runner = self.runner()
        runner._capture = MagicMock()
        runner._text = MagicMock(return_value=None)
        self.assertFalse(runner._press_once('nhan'))
        self.assertEqual(runner._text.call_count, 6)
        self.assertEqual(runner._capture.call_count, 6)
        runner.game.click.assert_not_called()

    def test_missing_coordinates_scroll_back_up_reopen_then_scan_down_again(self):
        runner = self.runner()
        runner._capture = MagicMock()
        events = []
        scans = 0
        reopened = False

        def scroll(*, up):
            events.append('up' if up else 'down')

        def header(*args, **kwargs):
            return (100, 100, 200, 30) if 'up' in events else None

        def click(bounds):
            nonlocal reopened
            reopened = True
            events.append('open')

        def node(preferred):
            nonlocal scans
            scans += 1
            if reopened and events[-1] == 'down':
                return {'coordinates': [894, 768], 'remaining': 66000000}, (100, 300, 100, 20)
            return None, None

        runner._scroll_territory = scroll
        runner._text = header
        runner._click = click
        runner._node = node
        result, bounds = runner._find_alliance_node()
        self.assertEqual(result['coordinates'], [894, 768])
        self.assertEqual(events, ['down'] * 5 + ['up', 'open', 'down'])
        self.assertEqual(events.count('open'), 1)

    def test_territory_fallback_accepts_truncated_label_but_rejects_left_panel_count(self):
        runner = self.runner()
        runner.frame = np.zeros((1035, 1545, 3), dtype=np.uint8)
        runner.words = [('Lãnh th: 187', (81, 798, 188, 36), .98),
                        ('Lãnh th', (984, 662, 126, 37), .99)]
        bounds = runner._territory_label_icon_bounds()
        self.assertEqual(bounds[0] + bounds[2] / 2, 1047)
        self.assertLess(bounds[1], 662)


class AllianceWorkflowTests(unittest.TestCase):
    def test_cli_attempts_only_one_alliance_march_on_the_current_character(self):
        game = MagicMock()
        world = ScreenDetection(ScreenState.WORLD_MAP, 1, 'map', armies_out=4)
        with patch.object(sys, 'argv', ['rok_automation', '--test-alliance-resource', '--emulator-index', '2']), \
             patch('rok_automation.__main__._build_game', return_value=game) as build, \
             patch.object(FarmingController, '_open_world_map_directly', return_value=('frame', world)), \
             patch.object(FarmingController, 'run') as farm, \
             patch.object(FarmingController, '_run_enabled_city_tasks') as city, \
             patch('rok_automation.automation.controller.ScreenDetector') as detector, \
             patch('rok_automation.automation.alliance_resource.AllianceResourceFarmer') as alliance:
            detector.return_value.detect.return_value = world
            alliance.return_value.run.return_value = 1
            self.assertEqual(main(), 0)
        self.assertEqual(build.call_args.args[0].emulator_index, 2)
        self.assertTrue(detector.return_value.detect.call_args.kwargs['read_armies'])
        alliance.return_value.run.assert_called_once_with('current account')
        farm.assert_not_called()
        city.assert_not_called()

    def test_standalone_alliance_action_requires_a_confirmed_free_march_slot(self):
        game, detector = MagicMock(), MagicMock()
        controller = FarmingController(game, detector=detector, log=lambda _: None)
        world = ScreenDetection(ScreenState.WORLD_MAP, 1, 'map')
        with patch.object(controller, '_open_world_map_directly', return_value=('frame', world)), \
             patch.object(controller, '_send_alliance_march', return_value=(1, True)) as send:
            for armies_out in range(5):
                with self.subTest(armies_out=armies_out):
                    send.reset_mock()
                    detector.detect.return_value = ScreenDetection(ScreenState.WORLD_MAP, 1, 'map', armies_out=armies_out)
                    self.assertEqual(controller.farm_current_alliance_node(), 1)
                    send.assert_called_once_with('current account', armies_out)
            self.assertEqual(controller._regular_dispatches, [])
            send.reset_mock()
            detector.detect.return_value = ScreenDetection(ScreenState.WORLD_MAP, 1, 'map', armies_out=5)
            self.assertEqual(controller.farm_current_alliance_node(), 0)
            detector.detect.return_value = world
            with self.assertRaisesRegex(FarmingError, 'march count'):
                controller.farm_current_alliance_node()
            send.assert_not_called()

    def test_alliance_runs_only_at_zero_and_reserves_one_slot(self):
        for armies_out in range(6):
            with self.subTest(armies_out=armies_out):
                self.assert_account_workflow(armies_out)

    def assert_account_workflow(self, armies_out):
        game, detector = MagicMock(), MagicMock()
        before = ScreenDetection(ScreenState.WORLD_MAP, 1, 'map', armies_out=armies_out,
                                 account_name='Vàng 6 mỏLM', preferred_resource=Resource.GOLD)
        logs = []
        controller = FarmingController(game, detector=detector, alliance_resource=True, log=logs.append,
                                       daily_rewards_flag_path=None)
        events = []
        runner = MagicMock()
        runner.run.side_effect = lambda name: events.append(('alliance', name)) or 1
        after = ScreenDetection(ScreenState.WORLD_MAP, 1, 'node', armies_out=0)
        detector.detect.side_effect = [before, before, after] if armies_out == 0 else [before]
        rewards = MagicMock()
        rewards.claim_all.side_effect = lambda: events.append(('rewards', None))
        rewards.ensure_city_view.return_value = True
        with patch.object(controller, '_should_claim_daily_rewards', return_value=True), \
             patch('rok_automation.automation.daily_reward.DailyRewardClaimer', return_value=rewards), \
             patch.object(controller, '_open_world_map_directly', return_value=('frame', before)), \
             patch.object(controller, '_farm_one_army', side_effect=lambda *args: events.append(('normal', args[0])) or True), \
             patch.object(controller, '_run_enabled_city_tasks'), \
             patch('rok_automation.automation.controller.load_recent_farmed_nodes', return_value=[]), \
             patch('rok_automation.automation.alliance_resource.AllianceResourceFarmer', return_value=runner):
            controller._farm_account()
        expected_events = [('rewards', None)]
        if armies_out == 0:
            expected_events.append(('alliance', 'Vàng 6 mỏLM'))
            runner.run.assert_called_once_with('Vàng 6 mỏLM')
            self.assertTrue(detector.detect.call_args.kwargs['read_armies'])
            expected_log = '[Alliance] Vàng 6 mỏLM has 0/5 marches out. Checking whether the alliance node is eligible.'
        else:
            runner.run.assert_not_called()
            expected_log = (
                f'[Alliance] Vàng 6 mỏLM is skipping the alliance node because {armies_out}/5 marches are already out.'
            )
        self.assertIn(expected_log, logs)
        expected_events.extend(('normal', slot) for slot in range(max(1, armies_out) + 1, 6))
        self.assertEqual(events, expected_events)
        self.assertEqual(controller.context.armies_dispatched, int(armies_out == 0))
        self.assertEqual(controller.context.starting_armies_out, armies_out)
        self.assertEqual(controller.context.preferred_resource, Resource.GOLD)
        self.assertEqual(controller.context.account_name, 'Vàng 6 mỏLM')


if __name__ == '__main__':
    unittest.main()
