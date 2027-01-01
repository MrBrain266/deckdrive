"""Camera faults, privacy, bounded handoff and drive-stop integration."""
import json
import multiprocessing as mp
import unittest
from unittest.mock import patch

from deckdrive.camera_backend import (CameraConfig, FrameMailbox, FAILED,
    MISSING_BACKEND, ENDED)
import test_gui


class FakeSession:
    def __init__(self):
        self.mailbox = FrameMailbox(mp.get_context("spawn"))
        self.closed = False

    def start(self, config): pass
    def close(self): self.closed = True
    def finished(self): return self.closed
    def reap(self): return self.closed


class CameraCoreTests(unittest.TestCase):
    def test_credentials_encoded_and_absent_from_repr(self):
        config = CameraConfig("127.0.0.1", "test@user", "private:/?#% value")
        self.assertIn("test%40user:private%3A%2F%3F%23%25%20value@", config.url())
        self.assertNotIn("test@user", repr(config))
        self.assertNotIn("private", repr(config))

    def test_only_hostnames_and_supported_streams(self):
        for host in ("", "rtsp://127.0.0.1", "a@host", "host/path", "x\nHeader", "-host", "file:test"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                CameraConfig(host, "test", "test").validate()
        with self.assertRaises(ValueError):
            CameraConfig("127.0.0.1", "test", "test", "../file").validate()

    def test_mailbox_keeps_latest_and_never_waits_on_locked_writer(self):
        box = FrameMailbox(mp.get_context("spawn"))
        box.publish(b"\x00\x00\x00", 1, 1, 10)
        box.publish(b"\xff\x00\x00", 1, 1, 11)
        result = box.read(0)
        self.assertEqual(result, (2, 11, 1, 1, b"\xff\x00\x00"))
        self.assertIsNone(box.read(2))
        with box.lock:
            self.assertIsNone(box.read(0))


class CameraGuiTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def connect(self):
        pane = self.window.camera
        pane.timer.stop()
        pane.session_factory = FakeSession
        pane.connect_camera(CameraConfig("127.0.0.1", "test-user", "test-password"))
        return pane

    def arm(self):
        self.window.toggle_network()
        self.window.drive.armed = True
        self.window.drive.output = (.2, -.2)
        return self.window.transport

    def test_camera_start_is_opt_in_and_disarms(self):
        self.assertIsNone(self.window.camera.session)
        transport = self.arm()
        self.connect()
        self.assertTrue(transport.closed)
        self.assertIsNone(self.window.transport)
        self.assertFalse(self.window.drive.armed)
        self.assertEqual(transport.sent[-3:], [(0, 0)] * 3)

    def test_address_file_remains_separate_from_saved_login(self):
        pane = self.connect()
        saved = pane.settings_path.read_text()
        self.assertEqual(json.loads(saved), {"host": "127.0.0.1", "stream": "stream2"})
        self.assertNotIn("test-user", saved)
        self.assertNotIn("test-password", saved)
        self.assertEqual(pane.storage.load_login(), ("test-user", "test-password"))

    def test_fresh_frame_then_stall_hides_image_and_latches_stop(self):
        pane = self.connect()
        with patch("deckdrive.camera.time.monotonic", return_value=10):
            pane.session.mailbox.publish(b"\xff\x00\x00", 1, 1, 10)
            pane.poll()
        self.assertFalse(pane.view.image.isNull())
        transport = self.arm()
        old = pane.session
        with patch("deckdrive.camera.time.monotonic", return_value=11.01):
            pane.poll()
        self.assertTrue(pane.view.image.isNull())
        self.assertTrue(old.closed)
        self.assertFalse(transport.closed)
        self.assertFalse(self.window.drive.armed)
        self.assertIsNone(pane.session)
        with patch("deckdrive.camera.time.monotonic", return_value=12):
            pane.poll()
        self.assertIsNone(pane.session)

    def test_backend_faults_stop_without_exposing_account(self):
        for state in (FAILED, MISSING_BACKEND, ENDED):
            pane = self.connect()
            transport = self.arm()
            pane.session.mailbox.status.value = state
            pane.poll()
            self.assertFalse(transport.closed)
            self.assertTrue(pane.view.image.isNull())
            self.assertNotIn("test-password", pane.view.message)
            self.assertIsNone(pane.session)

    def test_connect_timeout_and_dead_process(self):
        pane = self.connect()
        with patch("deckdrive.camera.time.monotonic", return_value=pane.started + 8.1):
            pane.poll()
        self.assertIsNone(pane.session)
        pane = self.connect()
        pane.session.closed = True
        pane.poll()
        self.assertIsNone(pane.session)

    def test_locked_decoder_does_not_block_stop_or_drive_tick(self):
        pane = self.connect()
        transport = self.arm()
        with pane.session.mailbox.lock:
            pane.poll()
            self.window.stop_button.click()
            self.window.tick()
        self.assertFalse(self.window.drive.armed)
        self.assertEqual(transport.sent[-1], (0, 0))

    def test_disconnect_and_shutdown_release_worker(self):
        pane = self.connect()
        session = pane.session
        transport = self.arm()
        pane.disconnect_camera()
        self.assertTrue(session.closed)
        self.assertTrue(transport.closed)
        pane = self.connect()
        session = pane.session
        self.window.shutdown()
        self.assertTrue(session.closed)
        self.assertFalse(pane.timer.isActive())

    def test_start_failure_is_sanitized(self):
        pane = self.window.camera
        with patch("deckdrive.camera.CameraSession.start", side_effect=RuntimeError("rtsp://SECRET")):
            pane.connect_camera(CameraConfig("127.0.0.1", "u", "p"))
        self.assertNotIn("SECRET", pane.view.message)
        self.assertIsNone(pane.session)
        self.assertIsNotNone(pane.retry_at)

    def test_retries_every_three_seconds_until_fresh_video(self):
        pane = self.connect()
        with patch("deckdrive.camera.time.monotonic", return_value=10):
            pane.session.mailbox.status.value = FAILED
            pane.poll()
        for start in (13, 16, 19):
            with patch("deckdrive.camera.time.monotonic", return_value=start - .01):
                pane.poll()
            self.assertIsNone(pane.session)
            with patch("deckdrive.camera.time.monotonic", return_value=start):
                pane.poll()
            self.assertIsNotNone(pane.session)
            self.assertIn("reconnecting", pane.status.text())
            with patch("deckdrive.camera.time.monotonic", return_value=start):
                if start < 19:
                    pane.session.mailbox.status.value = FAILED
                else:
                    pane.session.mailbox.publish(b"\x00\x00\x00", 1, 1, start)
                pane.poll()
        self.assertFalse(pane.reconnecting)
        self.assertIsNone(pane.retry_at)
        self.assertFalse(pane.view.image.isNull())

    def test_close_cancels_retry_and_forgets_session_account(self):
        for close in (self.window.camera.disconnect_camera, self.window.camera.shutdown):
            pane = self.connect()
            pane.fail("Simulated loss")
            deadline = pane.retry_at
            close()
            with patch("deckdrive.camera.time.monotonic", return_value=deadline + 10):
                pane.poll()
            self.assertIsNone(pane.session)
            self.assertIsNone(pane.active_config)
            self.assertIsNone(pane.retry_at)
            self.assertFalse(pane.disconnect_button.isEnabled())

    def test_loss_keeps_20hz_neutral_and_recovery_requires_manual_centered_arm(self):
        pane = self.connect()
        w = self.window
        tx = self.arm()
        w.input.axes = (.8, -.8)
        with patch("deckdrive.camera.time.monotonic", return_value=10):
            pane.fail("Simulated loss")
        count = len(tx.sent)
        with patch.object(w, "isActiveWindow", return_value=True):
            for i in range(1, 61):
                with patch("deckdrive.app.time.monotonic", return_value=10 + i * .05):
                    w.tick()
            self.assertEqual(tx.sent[count:], [(0, 0)] * 60)
            self.assertEqual(w.timer.interval(), 50)
            self.assertIs(w.transport, tx)
            self.assertFalse(tx.closed)
            with patch("deckdrive.app.time.monotonic", return_value=13):
                w.arm()
                self.assertFalse(w.drive.armed)
                pane.session.mailbox.publish(b"\x00\x00\x00", 1, 1, 13)
                pane.poll()
                w.arm()
                self.assertFalse(w.drive.armed)
            w.input.axes = (0, 0)
            for i in range(1, 13):
                with patch("deckdrive.app.time.monotonic", return_value=13 + i * .05):
                    w.tick()
                    self.assertFalse(w.drive.armed)
            with patch("deckdrive.app.time.monotonic", return_value=13.61):
                w.arm()
            self.assertTrue(w.drive.armed)
            self.assertEqual(w.drive.output, (0, 0))

    def test_fault_does_not_enable_udp_and_cancels_calibration(self):
        pane = self.connect()
        self.window.calibration.running = True
        pane.fail("Simulated loss")
        self.assertIsNone(self.window.transport)
        self.assertFalse(self.window.calibration.running)
        self.window.start_calibration()
        self.assertFalse(self.window.calibration.running)
        self.assertIn("camera video", self.window.cal_message.text())
