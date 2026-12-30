from dataclasses import replace, asdict
import math
import unittest
from unittest.mock import patch
from deckdrive.core import Calibration, Drive, Profile, Profiles, MINIMUM_FIELDS
import test_gui


class CalibrationCoreTests(unittest.TestCase):
    def test_each_channel_and_ceiling(self):
        for channel in range(4):
            c = Calibration()
            c.start(0, channel, .35)
            for i in range(1, 201):
                output = c.tick(i * .05, held=True, safe=True)
                self.assertEqual(output[1 - channel // 2], 0)
                self.assertLessEqual(abs(output[channel // 2]), .35)
            self.assertEqual(output[channel // 2], .35 * (1 if channel % 2 == 0 else -1))

    def test_release_captures_exact_wire_value_and_latches(self):
        c = Calibration()
        c.start(0, 1, .35)
        for i in range(1, 71):
            c.tick(i * .05, held=True, safe=True)
        last = c.output
        self.assertEqual(c.tick(3.55, held=False, safe=True), (0, 0))
        self.assertEqual(c.candidate, (1, abs(last[0])))
        self.assertEqual(c.tick(3.6, held=True, safe=True), (0, 0))

    def test_fault_stall_and_time_limit_discard(self):
        for fault in ('unsafe', 'stall', 'time_limit'):
            c = Calibration()
            c.start(0, 0, .35)
            for i in range(1, 400):
                c.tick(i * .05, held=True, safe=True)
            if fault == 'unsafe': c.tick(20, held=True, safe=False)
            if fault == 'stall': c.tick(20.3, held=True, safe=True)
            if fault == 'time_limit': c.tick(20, held=True, safe=True)
            self.assertFalse(c.running)
            self.assertEqual(c.output, (0, 0))
            self.assertIsNone(c.candidate)

    def test_new_test_clears_previous_candidate(self):
        c = Calibration()
        c.candidate = (0, .32)
        c.start(0, 3, .35)
        self.assertIsNone(c.candidate)
        self.assertEqual(c.output, (0, 0))

    def test_minimum_validation(self):
        for field in MINIMUM_FIELDS:
            for value in (-.1, .36, math.nan, math.inf):
                with self.assertRaises(ValueError):
                    replace(Profile(), **{field: value}).validate()

    def test_old_profile_defaults_to_zero_minimums(self):
        old = asdict(Profile())
        for key in MINIMUM_FIELDS: del old[key]
        restored = Profile(**old).validate()
        self.assertTrue(all(getattr(restored, key) == 0 for key in MINIMUM_FIELDS))

    def ready(self, **kw):
        d = Drive(replace(Profile(), **kw))
        for i in range(12): d.tick(i * .05, (0, 0))
        self.assertTrue(d.arm(.55))
        return d

    def test_four_floors_neutral_and_reversal(self):
        d = self.ready(left_forward_min=.32, left_reverse_min=.18,
                       right_forward_min=.30, right_reverse_min=.16)
        left, right = d.tick(.6, (-.151, -.151))
        self.assertGreaterEqual(left, .32)
        self.assertGreaterEqual(right, .30)
        self.assertEqual(d.tick(.65, (.151, .151)), (0, 0))
        left, right = d.tick(.7, (.151, .151))
        self.assertLessEqual(left, -.18)
        self.assertLessEqual(right, -.16)
        self.assertEqual(d.tick(.75, (0, 0)), (0, 0))

    def test_inversion_uses_packet_direction_floor(self):
        d = self.ready(invert_left=True, left_forward_min=.32, left_reverse_min=.18)
        left, _ = d.tick(.6, (-.151, 0))
        self.assertAlmostEqual(left, -.18, places=2)

    def test_minimum_never_overrides_stop_or_limit(self):
        d = self.ready(left_forward_min=.32)
        for i in range(1, 100):
            left, _ = d.tick(.55 + i * .05, (-1, 0))
            self.assertLessEqual(left, .35)
        self.assertEqual(d.tick(5.55, (-1, 0), stop_pressed=True), (0, 0))


class CalibrationGuiTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown
    def start_test(self):
        w = self.window
        w.toggle_network()
        w.tabs.setCurrentIndex(w.cal_page)
        w.input.axes = (0, 0)
        with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=10):
            w.start_calibration()
        self.assertTrue(w.calibration.running)
        for i in range(1, 21):
            with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=10+i*.05):
                w.tick()
        self.assertGreater(w.drive.output[0], 0)
        return w, w.transport

    def test_release_record_and_persist(self):
        w, tx = self.start_test()
        with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=11.01):
            w.release_calibration()
        self.assertEqual(tx.sent[-3:], [(0, 0)] * 3)
        self.assertTrue(w.cal_record.isEnabled())
        w.record_calibration()
        self.assertAlmostEqual(w.fields['left_forward_min'].value(), .05)
        w.save_calibration()
        self.assertIsNone(w.transport)
        self.assertFalse(w.drive.armed)
        saved = Profiles(w.store.path)
        self.assertAlmostEqual(saved.profiles[saved.selected].left_forward_min, .05)

    def test_calibration_faults_cannot_restart_while_held(self):
        for fault in ('estop', 'controller', 'sticks', 'focus', 'stall', 'tab'):
            with self.subTest(fault=fault):
                w, tx = self.start_test()
                if fault == 'estop': w.input.stopped = True
                if fault == 'controller': w.input.missing = True
                if fault == 'sticks': w.input.axes = (-1, 0)
                if fault == 'tab': w.tabs.setCurrentIndex(0)
                with patch.object(w, 'isActiveWindow', return_value=fault!='focus'), patch('deckdrive.app.time.monotonic', return_value=11.4 if fault=='stall' else 11.05):
                    w.tick()
                self.assertFalse(w.calibration.running)
                self.assertEqual(tx.sent[-1], (0, 0))
                self.assertIsNone(w.calibration.candidate)
                w.input.stopped = False
                w.input.missing = False
                w.input.axes = (0, 0)
                w.disable_network()

    def test_preview_cannot_calibrate(self):
        w = self.window
        w.preview_only = True
        w.tabs.setCurrentIndex(w.cal_page)
        w.start_calibration()
        self.assertFalse(w.calibration.running)
        self.assertIsNone(w.transport)

    def test_release_after_stall_discards_reading(self):
        w, tx = self.start_test()
        with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=12):
            w.release_calibration()
        self.assertIsNone(w.calibration.candidate)
        self.assertEqual(tx.sent[-1], (0, 0))

    def test_drag_out_stops_and_reentry_does_not_restart(self):
        from PySide6.QtCore import QPointF, QEvent, Qt
        from PySide6.QtGui import QMouseEvent
        w, tx = self.start_test()
        def move(point):
            event = QMouseEvent(QEvent.Type.MouseMove, point, point,
                Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            w.cal_hold.mouseMoveEvent(event)
        with patch.object(w, 'isActiveWindow', return_value=True), patch('deckdrive.app.time.monotonic', return_value=11.01):
            move(QPointF(-10, -10))
            self.assertFalse(w.calibration.running)
            move(QPointF(10, 10))
            self.assertFalse(w.calibration.running)
            self.assertFalse(w.cal_hold.isDown())
        self.assertEqual(tx.sent[-1], (0, 0))
