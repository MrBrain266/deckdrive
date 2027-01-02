import subprocess
import threading
import time
import unittest
from unittest.mock import patch

from deckdrive.camera_link import probe_ping, PingMonitor
from deckdrive.camera_backend import CameraConfig
from test_camera import FakeSession
import test_gui


class PingTests(unittest.TestCase):
    def test_only_real_echo_reply_produces_ping(self):
        samples = [
            (0, "Reply from 127.0.0.1: bytes=32 time<1ms TTL=128", "<1 ms"),
            (0, "64 bytes from 127.0.0.1: icmp_seq=1 ttl=64 time=2.43 ms", "2.43 ms"),
            (0, "Reply from 127.0.0.1: Destination host unreachable.", None),
            (0, "Average = 5ms", None),
            (0, "64 bytes from 127.0.0.2: ttl=64 time=2 ms", None),
            (1, "Request timed out.", None),
        ]
        for code, output, expected in samples:
            with self.subTest(output=output), patch("deckdrive.camera_link.subprocess.run",
                return_value=subprocess.CompletedProcess([], code, output, "")):
                self.assertEqual(probe_ping("127.0.0.1"), expected)
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("ping", 1.5)):
            with patch("deckdrive.camera_link.subprocess.run", side_effect=error):
                self.assertIsNone(probe_ping("127.0.0.1"))

    def test_slow_probe_never_blocks_reader_and_old_result_expires(self):
        entered, release = threading.Event(), threading.Event()
        def slow(_):
            entered.set()
            release.wait(2)
            return "3 ms"
        with patch("deckdrive.camera_link.probe_ping", side_effect=slow):
            monitor = PingMonitor("127.0.0.1")
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(monitor.text(), "unavailable")
                monitor.result = (time.monotonic(), "3 ms")
                self.assertEqual(monitor.text(), "3 ms")
                monitor.result = (time.monotonic() - 3, "3 ms")
                self.assertEqual(monitor.text(), "unavailable")
            finally:
                monitor.close()
                release.set()
                monitor.thread.join(2)
                self.assertFalse(monitor.thread.is_alive())


class OverlayTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def test_ping_and_loss_unavailable_until_evidence_without_motor_changes(self):
        w = self.window
        pane = w.camera
        pane.timer.stop()
        pane.session_factory = FakeSession
        pane.connect_camera(CameraConfig("127.0.0.1", "test", "test"))
        w.toggle_network()
        w.drive.armed, w.drive.output = True, (.2, -.2)
        tx = w.transport
        packets = list(tx.sent)
        pane.update_link()
        self.assertEqual(pane.view.link_text, "Ping: unavailable\nLoss: unavailable")
        pane.ping.result = (time.monotonic(), "5 ms")
        pane.update_link()
        self.assertEqual(pane.view.link_text, "Ping: 5 ms\nLoss: unavailable")
        self.assertTrue(w.drive.armed)
        self.assertEqual(w.drive.output, (.2, -.2))
        self.assertIs(w.transport, tx)
        self.assertEqual(tx.sent, packets)
        w.link_overlay.setChecked(False)
        self.assertIsNone(pane.ping)
        self.assertFalse(pane.view.link_overlay)
