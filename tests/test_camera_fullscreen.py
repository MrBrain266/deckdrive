"""Camera layout changes preserve drive state and all real safety stops."""
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest

import test_gui


class CameraFullscreenTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def test_tap_round_trip_preserves_arm_udp_mapping_and_layout(self):
        w = self.window
        w.show()
        self.app.processEvents()
        size = w.size()
        original_height = w.camera.height()
        w.diagnostics.setChecked(True)
        original_profile = vars(w.profile).copy()
        for network in (False, True):
            if network:
                w.toggle_network()
            for armed in (False, True):
                w.drive.armed = armed
                w.drive.output = (.2, -.2) if armed else (0, 0)
                output = w.drive.output
                tx = w.transport
                packets = list(tx.sent) if tx else None
                for expanded in (True, False):
                    QTest.mouseClick(w.camera.view, Qt.MouseButton.LeftButton)
                    self.app.processEvents()
                    self.assertEqual(w.camera_fullscreen, expanded)
                    self.assertEqual(w.drive.armed, armed)
                    self.assertEqual(w.drive.output, output)
                    self.assertIs(w.transport, tx)
                    if tx:
                        self.assertFalse(tx.closed)
                        self.assertEqual(tx.sent, packets)
                    self.assertEqual(w.tabs.currentIndex(), 0)
                    self.assertEqual(vars(w.profile), original_profile)
                    self.assertTrue(w.arm_badge.isVisible())
                    self.assertTrue(w.stop_button.isVisible())
                    self.assertTrue(w.rect().contains(w.stop_button.mapTo(w, QPoint(0, 0))))
                    self.assertEqual(w.size(), size)
                    self.assertEqual(w.drive_details.isVisible(), not expanded)
                    if expanded:
                        self.assertGreater(w.camera.height(), original_height)
                self.assertTrue(w.raw.isVisible())
                self.assertTrue(w.diagnostics.isChecked())

    def test_sticks_and_all_estops_work_expanded(self):
        w = self.window
        w.show()
        self.app.processEvents()
        w.toggle_network()
        w.camera.expand_button.click()
        self.assertTrue(w.camera_fullscreen)
        with patch.object(w, "isActiveWindow", return_value=True):
            for stop in (w.stop_button.click, lambda: QTest.keyClick(w, Qt.Key.Key_Escape),
                         lambda: QTest.keyClick(w, Qt.Key.Key_Space),
                         lambda: setattr(w.input, "stopped", True)):
                w.input.stopped = False
                w.drive.armed = True
                w.drive.last_tick = None
                w.input.axes = (-.5, -.5)
                w.tick()
                self.assertTrue(w.drive.armed)
                self.assertGreater(w.transport.sent[-1][0], 0)
                stop()
                w.tick()
                self.assertFalse(w.drive.armed)
                self.assertEqual(w.transport.sent[-1], (0, 0))
                self.assertTrue(w.camera_fullscreen)

    def test_real_page_and_focus_changes_still_disarm(self):
        w = self.window
        w.toggle_network()
        tx = w.transport
        w.drive.armed = True
        w.toggle_camera_fullscreen()
        w.tabs.setCurrentIndex(w.controls_page)
        self.assertFalse(w.drive.armed)
        self.assertFalse(w.camera_fullscreen)
        self.assertFalse(w.tabs.tabBar().isHidden())
        self.assertIs(w.transport, tx)
        w.tabs.setCurrentIndex(0)
        w.toggle_camera_fullscreen()
        w.drive.armed = True
        w.application_state(Qt.ApplicationState.ApplicationInactive)
        self.assertFalse(w.drive.armed)
        self.assertEqual(tx.sent[-1], (0, 0))
