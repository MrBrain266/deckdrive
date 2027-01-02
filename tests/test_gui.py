"""Headless Qt integration tests with an injected controller and transport."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from deckdrive.app import Window


class FakeInput:
    axes = (0, 0)
    stopped = False
    missing = False
    hats = []
    def devices(self): return [(0, "Test controller")]
    def select(self, index): pass
    def read(self, profile):
        if self.missing:
            raise RuntimeError("unplugged")
        return self.axes, self.stopped, list(self.axes), [1] if self.stopped else []
    def close(self): pass


class FakeTransport:
    def __init__(self, profile): self.sent = []; self.closed = False; self.fail = False
    def send(self, left, right):
        if self.fail: raise OSError("network failure")
        self.sent.append((left, right))
    def neutral(self): self.sent.extend([(0, 0)] * 3); return []
    def close(self): self.neutral(); self.closed = True; return []


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.input_patch = patch("deckdrive.app.Joystick", FakeInput)
        self.transport_patch = patch("deckdrive.app.UdpTransport", FakeTransport)
        self.ping_patch = patch("deckdrive.camera_link.probe_ping", return_value=None)
        self.ping_patch.start()
        self.input_patch.start(); self.transport_patch.start()
        self.window = Window(profile_path=Path(self.tmp.name) / "profiles.json")
        self.window.timer.stop()

    def tearDown(self):
        self.window.shutdown()
        self.window.deleteLater()
        self.app.processEvents()
        self.input_patch.stop(); self.transport_patch.stop()
        self.ping_patch.stop()
        self.tmp.cleanup()

    def armed(self):
        w = self.window
        w.toggle_network()
        w.drive.armed = True
        w.drive.output = (.3, -.3)
        return w, w.transport

    def test_default_network_off_and_20hz(self):
        self.assertIsNone(self.window.transport)
        self.assertEqual(self.window.timer.interval(), 50)

    def test_enable_only_sends_neutral(self):
        self.window.toggle_network()
        self.assertFalse(self.window.drive.armed)
        self.assertEqual(self.window.transport.sent, [(0, 0)])

    def test_estop_bypasses_ramp_and_latches(self):
        w, tx = self.armed()
        w.stop_button.click()
        self.assertFalse(w.drive.armed)
        self.assertEqual(w.drive.output, (0, 0))
        self.assertEqual(tx.sent[-3:], [(0, 0)] * 3)

    def test_setting_change_neutralizes_old_destination(self):
        w, tx = self.armed()
        w.fields["speed"].setValue(.5)
        self.assertIsNone(w.transport)
        self.assertTrue(tx.closed)
        self.assertEqual(tx.sent[-3:], [(0, 0)] * 3)
        self.assertFalse(w.drive.armed)

    def test_controller_loss_stops(self):
        w, tx = self.armed()
        w.input.missing = True
        w.tick()
        self.assertFalse(w.drive.armed)
        self.assertEqual(tx.sent[-1], (0, 0))

    def test_socket_error_disables_live(self):
        w, tx = self.armed()
        tx.fail = True
        w.tick()
        self.assertIsNone(w.transport)
        self.assertFalse(w.drive.armed)
        self.assertIn("OUTPUT FAULT", w.drive.reason)

    def test_shutdown_neutral(self):
        w, tx = self.armed()
        w.shutdown()
        self.assertTrue(tx.closed)
        self.assertEqual(tx.sent[-3:], [(0, 0)] * 3)

    def test_preview_mode_disables_live_button(self):
        other = Window(preview=True, profile_path=Path(self.tmp.name) / "other.json")
        self.assertFalse(other.network_button.isEnabled())
        other.toggle_network()
        self.assertIsNone(other.transport)
        other.shutdown()
        other.deleteLater()

    def test_focus_loss_neutralizes(self):
        w, tx = self.armed()
        w.application_state(Qt.ApplicationState.ApplicationInactive)
        self.assertFalse(w.drive.armed)
        self.assertEqual(tx.sent[-3:], [(0, 0)] * 3)

    def test_profile_switch_neutralizes(self):
        w, tx = self.armed()
        w.load_profile()
        self.assertIsNone(w.transport)
        self.assertTrue(tx.closed)
        self.assertFalse(w.drive.armed)

    def test_physical_stop_button_and_rearm(self):
        w, tx = self.armed()
        w.input.stopped = True
        with patch.object(w, 'isActiveWindow', return_value=True):
            w.tick()
            self.assertFalse(w.drive.armed)
            self.assertEqual(tx.sent[-1], (0, 0))
            w.arm()
            self.assertFalse(w.drive.armed)
            w.input.stopped = False
            w.input.axes = (0, 0)
            for i in range(12):
                with patch('deckdrive.app.time.monotonic', return_value=10 + i * .05):
                    w.tick()
            with patch('deckdrive.app.time.monotonic', return_value=10.6):
                w.arm()
            self.assertTrue(w.drive.armed)


if __name__ == "__main__": unittest.main()
