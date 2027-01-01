"""Profile compatibility, display-only state isolation, bounded video quality."""
import json
import multiprocessing as mp
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

from deckdrive.camera_backend import CameraConfig, FrameMailbox
from deckdrive.core import Profile, Profiles
from test_camera import FakeSession
import test_gui


class DisplayTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def test_defaults_old_profiles_and_invalid_settings(self):
        w = self.window
        self.assertTrue(w.profile.link_overlay)
        self.assertEqual(w.profile.camera_quality, "standard")
        self.assertTrue(w.link_overlay.isChecked())
        self.assertEqual(w.camera_quality.currentData(), "standard")
        w.store.path.write_text(json.dumps({"version": 1, "selected": "Old", "profiles": {"Old": {}}}))
        old = Profiles(w.store.path)
        self.assertEqual(old.profiles["Old"], Profile())
        for settings in ({"link_overlay": 1}, {"camera_quality": "unknown"}):
            with self.assertRaises(ValueError):
                replace(Profile(), **settings).validate()

    def test_display_changes_preserve_drive_network_and_pending_motor_edits(self):
        w = self.window
        for network in (False, True):
            if network:
                w.toggle_network()
            for armed in (False, True):
                drive, tx = w.drive, w.transport
                w.drive.armed, w.drive.output = armed, (.2, -.2)
                packets = list(tx.sent) if tx else None
                for overlay, quality in ((False, 1), (True, 0)):
                    w.link_overlay.setChecked(overlay)
                    w.camera_quality.setCurrentIndex(quality)
                    w.camera.view.grab()
                    self.assertIs(w.drive, drive)
                    self.assertIs(w.transport, tx)
                    self.assertEqual(w.drive.armed, armed)
                    self.assertEqual(w.drive.output, (.2, -.2))
                    self.assertEqual(tx.sent if tx else None, packets)
                    self.assertEqual(w.read_fields(), w.profile)
                    self.assertEqual(w.camera.view.link_overlay, overlay)
        w.fields["speed"].setValue(.2)
        w.camera_quality.setCurrentIndex(1)
        loaded = Profiles(w.store.path).profiles[w.store.selected]
        self.assertEqual(loaded.speed, .35)
        self.assertEqual(loaded.camera_quality, "higher")
        self.assertEqual(w.fields["speed"].value(), .2)

    def test_profile_load_restores_display_preferences(self):
        w = self.window
        w.store.profiles["Camera"] = replace(w.profile, link_overlay=False, camera_quality="higher")
        w.profile_names.addItem("Camera")
        w.profile_names.setCurrentText("Camera")
        w.load_profile()
        self.assertFalse(w.link_overlay.isChecked())
        self.assertFalse(w.camera.view.link_overlay)
        self.assertEqual(w.camera_quality.currentData(), "higher")
        self.assertEqual(w.camera.quality, "higher")
        self.assertEqual(w.read_fields(), w.profile)

    def test_quality_waits_for_reconnect_and_fps_is_measured(self):
        w = self.window
        pane = w.camera
        pane.timer.stop()
        pane.session_factory = FakeSession
        pane.connect_camera(CameraConfig("127.0.0.1", "test", "test"))
        session = pane.session
        w.camera_quality.setCurrentIndex(1)
        self.assertIs(pane.session, session)
        self.assertEqual(pane.active_config.quality, "standard")
        pane.stop_session(cancel=False)
        pane.start_attempt()
        self.assertEqual(pane.active_config.quality, "higher")
        self.assertEqual(pane.active_config.stream, "stream1")
        self.assertEqual(pane.timer.interval(), 33)
        now = time.monotonic()
        pane.fps_started, pane.fps_frames = now - 1, 14
        pane.session.mailbox.publish(b"\0\0\0", 1, 1, now)
        with patch("deckdrive.camera.time.monotonic", return_value=now):
            pane.poll()
        self.assertEqual(pane.display_fps, 15)
        self.assertIn("15.0 display fps", pane.status.text())
        self.assertIn("unverified on hardware", pane.status.text())

    def test_higher_mailbox_is_bounded_and_standard_stays_small(self):
        context = mp.get_context("spawn")
        standard = FrameMailbox(context)
        higher = FrameMailbox(context, "higher")
        self.assertEqual(len(standard.pixels), 640 * 360 * 3)
        self.assertEqual(len(higher.pixels), 1280 * 720 * 3)
        pixels = bytes(1280 * 720 * 3)
        higher.publish(pixels, 1280, 720, 1)
        self.assertEqual(higher.read(0)[2:4], (1280, 720))
        with self.assertRaises(ValueError):
            standard.publish(pixels, 1280, 720, 1)
        with self.assertRaises(ValueError):
            higher.publish(bytes(1281 * 720 * 3), 1281, 720, 1)
