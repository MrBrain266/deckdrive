from dataclasses import replace
import unittest
from unittest.mock import patch
from deckdrive.core import Calibration, Profile, Profiles, MINIMUM_FIELDS
from deckdrive.presets import PRESETS, make_preset
import test_gui


class WorkflowCoreTests(unittest.TestCase):
    def test_fixed_test_exact_channel_and_five_second_limit(self):
        for channel in range(4):
            c = Calibration()
            c.start(10, channel, .35, fixed_value=.18)
            for i in range(1, 100):
                result = c.tick(10 + i * .05, held=True, safe=True)
                self.assertEqual(result[channel // 2], .18 * (1 if channel % 2 == 0 else -1))
                self.assertEqual(result[1 - channel // 2], 0)
            self.assertEqual(c.tick(15, held=True, safe=True), (0, 0))
            self.assertFalse(c.running)
            self.assertIsNone(c.candidate)
            self.assertEqual(c.tick(15.05, held=True, safe=True), (0, 0))

    def test_fixed_test_rejects_outside_cap(self):
        for value in (0, -.1, .36, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                Calibration().start(0, 0, .35, fixed_value=value)

    def test_presets_clear_thresholds_and_never_raise_limit(self):
        for i in range(len(PRESETS)):
            for speed in (.2, .8):
                current = replace(Profile(), speed=speed, left_forward_min=.1, port=9999, stop_button=4)
                p = make_preset(i, current)
                self.assertLessEqual(p.speed, speed)
                self.assertEqual(p.port, 9999)
                self.assertEqual(p.stop_button, 4)
                self.assertTrue(all(getattr(p, f) == 0 for f in MINIMUM_FIELDS))

    def test_role_names_validate(self):
        for value in ('', ' ', 'x'*29, 'motor\n1', 3):
            with self.assertRaises(ValueError): replace(Profile(), left_label=value).validate()


class WorkflowGuiTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def test_full_sequence_stages_then_persists(self):
        w = self.window
        w.tabs.setCurrentIndex(w.cal_page)
        w.cal_mode.setCurrentIndex(1)
        values = (.32, .18, .30, .17)
        for channel, value in enumerate(values):
            self.assertEqual(w.cal_channel.currentIndex(), channel)
            self.assertFalse(w.cal_save.isEnabled())
            w.cal_value.setValue(value)
            w.cal_record.click()
            self.assertFalse(w.calibration.running)
            self.assertEqual(w.drive.output, (0, 0))
            self.assertEqual(getattr(w.profile, MINIMUM_FIELDS[channel]), 0)
        self.assertTrue(w.cal_save.isEnabled())
        w.save_calibration()
        restored = Profiles(w.store.path)
        p = restored.profiles[restored.selected]
        self.assertEqual(tuple(getattr(p, k) for k in MINIMUM_FIELDS), values)
        self.assertIsNone(w.transport)
        self.assertFalse(w.drive.armed)

    def test_manual_updates_only_selected_minimum(self):
        w = self.window
        w.fields['left_forward_min'].setValue(.32)
        w.apply_settings()
        w.cal_channel.setCurrentIndex(3)
        w.cal_value.setValue(.18)
        w.record_calibration()
        w.save_calibration()
        self.assertEqual(w.profile.left_forward_min, .32)
        self.assertEqual(w.profile.right_reverse_min, .18)
        self.assertEqual(w.profile.left_reverse_min, 0)

    def test_retest_then_adjust_stops_and_next_never_starts(self):
        w = self.window
        w.toggle_network()
        w.tabs.setCurrentIndex(w.cal_page)
        w.cal_mode.setCurrentIndex(1)
        w.cal_value.setValue(.32)
        with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=10):
            w.start_calibration(fixed=True)
        self.assertTrue(w.calibration.running)
        self.assertFalse(w.cal_plus.isEnabled())
        with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=10.05):
            w.tick()
            self.assertEqual(w.transport.sent[-1], (.32, 0))
            w.release_calibration()
        self.assertEqual(w.transport.sent[-1], (0, 0))
        w.cal_plus.click()
        self.assertEqual(w.cal_value.value(), .33)
        self.assertEqual(w.transport.sent[-1], (0, 0))
        w.cal_record.click()
        self.assertEqual(w.cal_channel.currentIndex(), 1)
        self.assertFalse(w.calibration.running)
        self.assertFalse(w.drive.armed)

    def test_fixed_test_faults_latch(self):
        w = self.window
        for fault in ('focus','controller','sticks','estop','stall','tab'):
            w.input.missing = False
            w.input.stopped = False
            w.input.axes = (0, 0)
            if not w.transport: w.toggle_network()
            w.tabs.setCurrentIndex(w.cal_page)
            w.cal_value.setValue(.18)
            with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=10):
                w.start_calibration(fixed=True)
            self.assertTrue(w.calibration.running)
            if fault == 'controller': w.input.missing = True
            if fault == 'sticks': w.input.axes = (1, 0)
            if fault == 'estop': w.input.stopped = True
            if fault == 'tab': w.tabs.setCurrentIndex(0)
            with patch.object(w, 'isActiveWindow', return_value=fault!='focus'), patch('deckdrive.app.time.monotonic', return_value=10.3 if fault=='stall' else 10.05):
                w.tick()
            self.assertFalse(w.calibration.running)
            self.assertFalse(w.cal_test.isDown())
            self.assertEqual(w.transport.sent[-1], (0, 0))
            self.assertIsNone(w.calibration.candidate)

    def test_channel_and_profile_clear_unaccepted_value(self):
        w = self.window
        w.cal_value.setValue(.32)
        w.cal_channel.setCurrentIndex(2)
        self.assertIsNone(w.calibration.candidate)
        self.assertEqual(w.cal_value.value(), 0)
        w.cal_value.setValue(.18)
        w.load_profile()
        self.assertIsNone(w.calibration.candidate)
        self.assertEqual(w.cal_completed, set())

    def test_incomplete_full_sequence_cannot_save(self):
        w = self.window
        w.cal_mode.setCurrentIndex(1)
        w.cal_value.setValue(.32)
        w.record_calibration()
        w.save_calibration()
        self.assertFalse(w.store.path.exists())
        self.assertEqual(w.profile.left_forward_min, 0)

    def test_preset_creates_unique_profile_and_preserves_old(self):
        w = self.window
        original = w.profile
        w.toggle_network()
        tx = w.transport
        w.preset_names.setCurrentIndex(3)
        w.create_preset()
        self.assertTrue(tx.closed)
        self.assertIsNone(w.transport)
        self.assertEqual(w.profile.left_label, 'Motor A')
        self.assertEqual(w.motor_titles[0].text(), 'Motor A')
        self.assertEqual(w.store.profiles['Steam Deck robot'], original)
        w.create_preset()
        self.assertEqual(len(w.store.profiles), 3)
        restored = Profiles(w.store.path)
        self.assertEqual(restored.profiles[restored.selected].right_label, 'Motor B')

    def test_settings_edits_reset_full_progress(self):
        w = self.window
        w.cal_mode.setCurrentIndex(1)
        w.cal_value.setValue(.32)
        w.record_calibration()
        self.assertEqual(w.cal_completed, {0})
        w.fields['deadzone'].setValue(.16)
        self.assertEqual(w.cal_completed, set())
        self.assertFalse(w.cal_save.isEnabled())

    def test_each_configuration_page_stops_drive(self):
        w = self.window
        w.toggle_network()
        tx = w.transport
        for page in (w.robot_page, w.controls_page, w.profiles_page, w.cal_page):
            w.tabs.setCurrentIndex(0)
            w.drive.armed = True
            w.drive.output = (.3, -.3)
            w.tabs.setCurrentIndex(page)
            self.assertFalse(w.drive.armed)
            self.assertEqual(w.drive.output, (0, 0))
            self.assertEqual(tx.sent[-1], (0, 0))

    def test_motor_card_opens_correct_manual_calibration(self):
        from PySide6.QtWidgets import QPushButton
        w = self.window
        w.tabs.setCurrentIndex(w.robot_page)
        w.motor_cards[1].click()
        self.assertEqual(w.motor_editor.currentIndex(), 1)
        panel = w.motor_editor.currentWidget()
        button = next(b for b in panel.findChildren(QPushButton) if b.text() == 'Calibrate this motor')
        button.click()
        self.assertEqual(w.tabs.currentIndex(), w.cal_page)
        self.assertEqual(w.cal_channel.currentIndex(), 2)
        self.assertEqual(w.cal_mode.currentIndex(), 0)
        self.assertFalse(w.calibration.running)
        self.assertFalse(w.drive.armed)

    def test_guided_progress_and_manual_direction_display(self):
        w = self.window
        w.cal_mode.setCurrentIndex(1)
        self.assertFalse(w.cal_progress.isHidden())
        self.assertTrue(w.cal_channel.isHidden())
        w.cal_value.setValue(.18)
        w.record_calibration()
        self.assertEqual(w.cal_progress.value(), 1)
        self.assertEqual(w.cal_channel.currentIndex(), 1)
        self.assertIn('reverse', w.cal_direction_title.text())
        self.assertFalse(w.calibration.running)
        w.cal_mode.setCurrentIndex(0)
        self.assertTrue(w.cal_progress.isHidden())
        self.assertFalse(w.cal_channel.isHidden())
