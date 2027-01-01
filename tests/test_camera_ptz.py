import logging
import io
from contextlib import redirect_stdout, redirect_stderr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
import uuid
from urllib.parse import quote

from deckdrive.camera_backend import CameraConfig
from deckdrive.camera_ptz import (PtzInput, PtzWorker, OnvifCamera, DIRECTIONS,
                                 camera_inputs, safe_error)
from deckdrive.camera_storage import CameraStorage
import test_gui
from test_camera import FakeSession


def wait_for(predicate):
    deadline = time.monotonic() + 3
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError("Worker did not reach expected state")
        time.sleep(.01)


class InputTests(unittest.TestCase):
    def test_hat_read_failure_does_not_change_motor_sample(self):
        from deckdrive.inputs import Joystick
        from deckdrive.core import Profile
        joystick = Joystick.__new__(Joystick)
        joystick.device = Mock()
        joystick.device.get_numaxes.return_value = 4
        joystick.device.get_numbuttons.return_value = 4
        joystick.device.get_axis.side_effect = [.1, .2, .3, .4]
        joystick.device.get_button.return_value = False
        joystick.device.get_numhats.side_effect = RuntimeError("unsupported hat")
        with patch("deckdrive.inputs.pygame.event.get", return_value=[]):
            axes, stopped, _, _ = joystick.read(Profile())
        self.assertEqual(axes, (.2, .4))
        self.assertFalse(stopped)
        with self.assertRaises(ValueError):
            camera_inputs(joystick.hats, [], {}, 1)

    def test_hat_buttons_and_estop_conflicts(self):
        self.assertEqual(camera_inputs([(1, -1)], [2], {"X": 2}, 1), ((1, -1), True))
        mapping = dict(zip(DIRECTIONS, (4, 5, 6, 7)))
        mapping["X"] = 2
        self.assertEqual(camera_inputs([], [4, 7], mapping, 1), ((1, 1), False))
        for bad in ({"X": 1}, {"D-pad up": 1}, {"X": 2, "D-pad up": 2}):
            with self.assertRaises(ValueError):
                camera_inputs([(0, 0)], [], bad, 1)
        with self.assertRaises(ValueError):
            camera_inputs([(0, 0), (0, 0)], [], {}, 1)

    def test_release_stop_x_edge_and_fresh_press_after_inhibit(self):
        worker = Mock()
        controls = PtzInput()
        controls.feed(worker, (1, 0), True, True)
        worker.move.assert_not_called()
        controls.feed(worker, (0, 0), False, True)
        controls.feed(worker, (1, 0), False, True)
        controls.feed(worker, (0, 0), False, True)
        worker.stop.assert_called_once()
        for _ in range(10):
            controls.feed(worker, (0, 0), True, True)
        worker.request.assert_called_once_with("recall")
        controls.feed(worker, (1, 0), False, False)
        controls.feed(worker, (1, 0), False, True)
        self.assertEqual(worker.move.call_count, 1)
        controls.feed(worker, (0, 0), False, True)
        controls.feed(worker, (1, 1), False, True)
        worker.stop.reset_mock()
        controls.feed(worker, (0, 1), False, True)
        worker.stop.assert_called_once()
        worker.move.assert_called_with((0, 1))


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage = CameraStorage(self.tmp.name)
        self.config = CameraConfig("127.0.0.1", uuid.uuid4().hex, uuid.uuid4().hex)
        self.backend = Mock(is_c207=True)
        self.backend.position.return_value = {"x": 0, "y": 0, "space": "test"}
        self.worker = PtzWorker(self.config, self.storage, lambda _: self.backend)
        self.addCleanup(self.close)

    def close(self):
        self.worker.close()
        self.worker.thread.join(3)
        self.assertFalse(self.worker.thread.is_alive())

    def test_release_and_expired_input_stop(self):
        self.worker.move((1, 0))
        wait_for(lambda: self.backend.move.called)
        self.worker.stop()
        wait_for(lambda: self.backend.stop.called)
        count = self.backend.move.call_count
        time.sleep(.5)
        self.assertEqual(self.backend.move.call_count, count)
        self.backend.stop.reset_mock()
        self.worker.move((0, 1))
        wait_for(lambda: self.backend.stop.called)

    def test_stop_during_initialization_discards_stale_motion(self):
        entered, release = threading.Event(), threading.Event()
        def factory(_):
            entered.set()
            release.wait(2)
            return self.backend
        self.worker.factory = factory
        self.worker.move((1, 0))
        self.assertTrue(entered.wait(1))
        self.worker.stop()
        release.set()
        wait_for(lambda: self.backend.stop.called)
        self.backend.move.assert_not_called()

    def test_failed_move_stops_without_retry_and_redacts_error(self):
        self.backend.move.side_effect = RuntimeError("refused " + self.config.password)
        self.worker.move((1, 0))
        wait_for(lambda: self.worker.failed and self.backend.stop.called)
        for _ in range(6):
            self.worker.move((1, 0))
            time.sleep(.1)
        self.assertEqual(self.backend.move.call_count, 1)
        result = self.worker.take_result()
        self.assertIn("refused", result[1])
        self.assertNotIn(self.config.password, result[1])

    def test_local_rest_save_and_recall_once(self):
        preset = {"camera": "device", "profile": "profile", "position": {"x": 0, "y": 0}}
        self.backend.rest.return_value = preset
        self.worker.request("save")
        wait_for(lambda: self.storage.path("camera-rest.json").exists())
        self.worker.request("recall")
        wait_for(lambda: self.backend.recall.called)
        time.sleep(.2)
        self.backend.recall.assert_called_once_with(preset)

    def test_failed_local_save_never_reports_success(self):
        from deckdrive.camera_storage import StorageError
        self.backend.rest.return_value = {"camera": "device", "profile": "profile", "preset_token": "rest"}
        with patch.object(self.storage, "save_rest", side_effect=StorageError("Cannot save local rest")):
            self.worker.request("save")
            wait_for(lambda: self.worker.failed)
        self.assertEqual(self.worker.take_result(), ("error", "Cannot save local rest"))
        self.assertIsNone(self.worker.take_result())

    def test_native_rest_saved_readable_then_recalled(self):
        preset = {"camera": "device", "profile": "profile", "preset_token": "rest"}
        self.backend.rest.return_value = preset
        self.worker.request("save")
        wait_for(lambda: not self.worker.results.empty())
        self.assertEqual(self.worker.take_result()[0], "saved")
        self.assertEqual(self.storage.load_rest(), preset)
        self.worker.request("recall")
        wait_for(lambda: self.backend.recall.called)
        self.backend.recall.assert_called_once_with(preset)

    def test_close_sends_stop_after_inflight_move(self):
        entered, release = threading.Event(), threading.Event()
        def move(_):
            entered.set()
            release.wait(2)
        self.backend.move.side_effect = move
        self.worker.move((1, 0))
        self.assertTrue(entered.wait(1))
        self.worker.close()
        release.set()
        self.worker.thread.join(2)
        self.backend.stop.assert_called_once()

    def test_error_scrubs_encoded_login_and_security_xml(self):
        error = f"Denied {self.config.username} {quote(self.config.password)} <wsse:Security>private</wsse:Security>"
        result = safe_error(error, self.config)
        self.assertNotIn(self.config.username, result)
        self.assertNotIn(self.config.password, result)
        self.assertNotIn("private", result)
        self.assertIn("Denied", result)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        from datetime import timedelta
        self.camera = OnvifCamera.__new__(OnvifCamera)
        self.camera.ptz = Mock()
        self.camera.token, self.camera.identity = "profile", "camera"
        self.camera.node_token = "node"
        self.camera.default_space = "space"
        self.camera.ptz.GetNode.return_value = NS(MaximumNumberOfPresets=0)
        space = NS(URI="space", XRange=NS(Min=-1, Max=1), YRange=NS(Min=-1, Max=1))
        self.camera.spaces = NS(ContinuousPanTiltVelocitySpace=[space], AbsolutePanTiltPositionSpace=[space])
        self.camera.timeout_range = NS(Min=timedelta(seconds=.1), Max=timedelta(seconds=5))

    def test_move_timeout_axes_and_stop(self):
        self.camera.move((-1, 1))
        args = self.camera.ptz.ContinuousMove.call_args.kwargs
        self.assertEqual(args["Velocity"]["PanTilt"], {"x": -.3, "y": .3, "space": "space"})
        self.assertEqual(args["Timeout"].total_seconds(), 1)
        self.camera.stop()
        self.camera.ptz.Stop.assert_called_once_with(ProfileToken="profile", PanTilt=True, Zoom=False)

    def test_rest_identity_range_and_no_home(self):
        self.camera.ptz.GetStatus.return_value = NS(Position=NS(PanTilt=NS(x=.2, y=-.2, space="space")))
        preset = self.camera.rest()
        self.camera.recall(preset)
        self.camera.ptz.AbsoluteMove.assert_called_once()
        for wrong in ({**preset, "camera": "other"}, {**preset, "position": {"x": float("nan"), "y": 0, "space": "space"}}):
            with self.assertRaises(ValueError):
                self.camera.recall(wrong)
        self.camera.ptz.GotoHomePosition.assert_not_called()

    def test_native_preset_works_without_absolute_position_and_reuses_owned_token(self):
        c = self.camera
        c.spaces.AbsolutePanTiltPositionSpace = []
        c.ptz.GetNode.return_value = NS(MaximumNumberOfPresets=8)
        c.ptz.GetPresets.side_effect = [[], [NS(token="rest")], [NS(token="rest")],
                                       [NS(token="rest")], [NS(token="rest")]]
        c.ptz.SetPreset.return_value = "rest"
        preset = c.rest()
        self.assertNotIn("PresetToken", c.ptz.SetPreset.call_args.kwargs)
        c.recall(preset)
        c.ptz.GotoPreset.assert_called_once_with(ProfileToken="profile", PresetToken="rest")
        self.assertEqual(c.rest(preset), preset)
        self.assertEqual(c.ptz.SetPreset.call_args.kwargs["PresetToken"], "rest")
        c.ptz.GetStatus.assert_not_called()
        c.ptz.AbsoluteMove.assert_not_called()
        c.ptz.GotoHomePosition.assert_not_called()

    def test_missing_absolute_space_uses_advertised_default(self):
        self.camera.ptz.GetStatus.return_value = NS(Position=NS(PanTilt=NS(x=.2, y=-.2, space=None)))
        self.assertEqual(self.camera.rest()["position"]["space"], "space")

    def test_rest_unsupported_and_unconfirmed_native_preset_report_failure(self):
        c = self.camera
        c.spaces.AbsolutePanTiltPositionSpace = []
        with self.assertRaisesRegex(ValueError, "neither presets nor absolute"):
            c.rest()
        c.ptz.GetNode.return_value = NS(MaximumNumberOfPresets=8)
        c.ptz.SetPreset.return_value = "missing"
        c.ptz.GetPresets.return_value = []
        with self.assertRaisesRegex(ValueError, "did not confirm"):
            c.rest()
        with self.assertRaisesRegex(ValueError, "preset is missing"):
            c.recall({"camera": "camera", "profile": "profile", "preset_token": "missing"})
        c.ptz.GotoPreset.assert_not_called()

    def test_real_pinned_client_soap_fault_no_retry_or_secret_output(self):
        from onvif import ONVIFClient
        from lxml import etree
        config = CameraConfig("127.0.0.1", uuid.uuid4().hex, uuid.uuid4().hex)
        operations = []
        fault = "Camera refused this movement"
        responses = {
            "GetServices": "<tds:GetServicesResponse/>",
            "GetDeviceInformation": "<tds:GetDeviceInformationResponse><tds:Manufacturer>Test</tds:Manufacturer><tds:Model>C207</tds:Model><tds:FirmwareVersion>test</tds:FirmwareVersion><tds:SerialNumber>synthetic</tds:SerialNumber><tds:HardwareId>test</tds:HardwareId></tds:GetDeviceInformationResponse>",
            "GetProfiles": '<trt:GetProfilesResponse><trt:Profiles token="profile"><tt:Name>Test</tt:Name><tt:PTZConfiguration token="config"><tt:Name>PTZ</tt:Name><tt:UseCount>1</tt:UseCount><tt:NodeToken>node</tt:NodeToken></tt:PTZConfiguration></trt:Profiles></trt:GetProfilesResponse>',
            "GetConfigurationOptions": '<tptz:GetConfigurationOptionsResponse><tptz:PTZConfigurationOptions><tt:Spaces><tt:ContinuousPanTiltVelocitySpace><tt:URI>space</tt:URI><tt:XRange><tt:Min>-1</tt:Min><tt:Max>1</tt:Max></tt:XRange><tt:YRange><tt:Min>-1</tt:Min><tt:Max>1</tt:Max></tt:YRange></tt:ContinuousPanTiltVelocitySpace></tt:Spaces><tt:PTZTimeout><tt:Min>PT0.1S</tt:Min><tt:Max>PT5S</tt:Max></tt:PTZTimeout></tptz:PTZConfigurationOptions></tptz:GetConfigurationOptionsResponse>',
            "Stop": "<tptz:StopResponse/>",
            "GetNode": '<tptz:GetNodeResponse><tptz:PTZNode token="node"><tt:SupportedPTZSpaces/><tt:MaximumNumberOfPresets>8</tt:MaximumNumberOfPresets><tt:HomeSupported>false</tt:HomeSupported></tptz:PTZNode></tptz:GetNodeResponse>',
            "GetPresets": '<tptz:GetPresetsResponse><tptz:Preset token="rest"><tt:Name>DeckDrive rest</tt:Name></tptz:Preset></tptz:GetPresetsResponse>',
            "SetPreset": '<tptz:SetPresetResponse><tptz:PresetToken>rest</tptz:PresetToken></tptz:SetPresetResponse>',
            "GotoPreset": '<tptz:GotoPresetResponse/>',
        }
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_POST(self):
                root = etree.fromstring(self.rfile.read(int(self.headers["Content-Length"])))
                operation = etree.QName(root.find("{http://www.w3.org/2003/05/soap-envelope}Body")[0]).localname
                operations.append(operation)
                if operation == "ContinuousMove":
                    payload = f'<s:Fault><s:Code><s:Value>s:Sender</s:Value></s:Code><s:Reason><s:Text xml:lang="en">{fault} {config.username} {config.password}</s:Text></s:Reason></s:Fault>'
                else:
                    payload = responses[operation]
                data = (f'<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="http://www.onvif.org/ver10/device/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema" xmlns:trt="http://www.onvif.org/ver10/media/wsdl" xmlns:tptz="http://www.onvif.org/ver20/ptz/wsdl"><s:Body>{payload}</s:Body></s:Envelope>').encode()
                self.send_response(500 if operation == "ContinuousMove" else 200)
                self.send_header("Content-Type", "application/soap+xml")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        captured = io.StringIO()
        handler = logging.StreamHandler(captured)
        logging.getLogger().addHandler(handler)
        try:
            def client(host, port, user, password, **kwargs):
                return ONVIFClient(host, server.server_port, user, password, **kwargs)
            with patch("onvif.ONVIFClient", side_effect=client), redirect_stdout(captured), redirect_stderr(captured):
                camera = OnvifCamera(config)
                with self.assertRaises(Exception) as raised:
                    camera.move((1, 0))
                message = safe_error(raised.exception, config)
                camera.stop()
                camera.recall(camera.rest())
            self.assertIn(fault, message)
            self.assertEqual(operations.count("ContinuousMove"), 1)
            self.assertEqual(operations.count("SetPreset"), 1)
            self.assertEqual(operations.count("GotoPreset"), 1)
            for secret in (config.username, config.password):
                self.assertNotIn(secret, captured.getvalue() + message)
                root = Path(__file__).resolve().parents[1]
                for path in [*root.glob("*.md"), *root.glob("*.txt"), *root.glob("deckdrive/*.py"), *root.glob("tests/*.py"), *root.glob("docs/*.md")]:
                    self.assertNotIn(secret, path.read_text(encoding="utf-8"))
        finally:
            logging.getLogger().removeHandler(handler)
            server.shutdown()
            server.server_close()
            server_thread.join(2)


class PtzGuiTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def connected(self):
        pane = self.window.camera
        pane.timer.stop()
        pane.session_factory = FakeSession
        config = CameraConfig("127.0.0.1", uuid.uuid4().hex, uuid.uuid4().hex)
        pane.connect_camera(config)
        pane.last_frame = time.monotonic()
        worker = Mock(result=None, failed=False)
        worker.take_result.return_value = None
        worker.thread.is_alive.return_value = False
        pane.ptz_factory = Mock(return_value=worker)
        return pane, worker, config

    def test_ptz_move_release_recall_and_set_rest_preserve_motors(self):
        pane, worker, _ = self.connected()
        w = self.window
        for network in (False, True):
            if network:
                w.toggle_network()
            for armed in (False, True):
                w.drive.armed, w.drive.output = armed, (.2, -.2)
                tx = w.transport
                packets = list(tx.sent) if tx else None
                pane.camera_input([(0, 0)], [], {"X": 2}, 1, True)
                pane.camera_input([(1, 0)], [], {"X": 2}, 1, True)
                pane.camera_input([(0, 0)], [], {"X": 2}, 1, True)
                for _ in range(4):
                    pane.camera_input([(0, 0)], [2], {"X": 2}, 1, True)
                pane.set_rest()
                self.assertEqual(w.drive.armed, armed)
                self.assertEqual(w.drive.output, (.2, -.2))
                self.assertIs(w.transport, tx)
                if tx:
                    self.assertEqual(tx.sent, packets)
                    self.assertFalse(tx.closed)
        self.assertEqual(worker.request.call_args_list.count(unittest.mock.call("recall")), 4)

    def test_focus_disconnect_loss_and_close_request_stop(self):
        from PySide6.QtCore import Qt
        for action in (lambda: self.window.application_state(Qt.ApplicationState.ApplicationInactive),
                       self.window.camera.disconnect_camera,
                       lambda: self.window.camera.fail("simulated loss"), self.window.shutdown):
            pane, worker, _ = self.connected()
            pane.ptz = worker
            action()
            self.assertTrue(worker.stop.called)

    def test_ip_keeps_login_and_forget_removes_it(self):
        pane, _, config = self.connected()
        pane.save_settings(CameraConfig("127.0.0.2", config.username, config.password))
        self.assertEqual(pane.storage.load_login(), (config.username, config.password))
        self.assertNotIn(config.password, pane.settings_path.read_text())
        pane.forget_login()
        self.assertEqual(pane.storage.load_login(), ("", ""))
        self.assertEqual(pane.saved_host, "127.0.0.2")

    def test_conflict_never_changes_safety_binding(self):
        pane, worker, _ = self.connected()
        profile = self.window.profile
        pane.camera_input([(1, 0)], [1], {"X": 1}, 1, True)
        worker.move.assert_not_called()
        self.assertEqual(self.window.profile, profile)
        self.assertIn("conflict", pane.ptz_status.toPlainText())

    def test_slow_ptz_keeps_drive_tick_responsive_and_estop_available(self):
        pane, _, _ = self.connected()
        entered, release = threading.Event(), threading.Event()
        backend = Mock(is_c207=True)
        backend.position.return_value = {"x": 0, "y": 0}
        def slow_move(_):
            entered.set()
            release.wait(2)
        backend.move.side_effect = slow_move
        pane.ptz_factory = lambda config, storage: PtzWorker(config, storage, lambda _: backend)
        w = self.window
        w.toggle_network()
        tx = w.transport
        w.drive.armed = True
        w.input.axes = (-.5, -.5)
        try:
            with patch.object(w, "isActiveWindow", return_value=True):
                w.tick()
                w.input.hats = [(1, 0)]
                w.tick()
                self.assertTrue(entered.wait(1))
                start = time.monotonic()
                for _ in range(10):
                    w.tick()
                self.assertLess(time.monotonic() - start, .2)
                self.assertTrue(w.drive.armed)
                self.assertIs(w.transport, tx)
                self.assertFalse(tx.closed)
                self.assertEqual(len(tx.sent), 13)
                w.stop_button.click()
                self.assertFalse(w.drive.armed)
                self.assertEqual(tx.sent[-1], (0, 0))
        finally:
            release.set()
        wait_for(lambda: backend.stop.called)

    def test_long_error_cannot_hide_estop_or_verification(self):
        from deckdrive.presentation import STYLE
        from PySide6.QtGui import QFontDatabase
        font = Path("C:/Windows/Fonts/segoeui.ttf")
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))
        w = self.window
        w.setStyleSheet(STYLE)
        w.resize(1280, 800)
        w.camera.ptz_status.setPlainText("Camera refused movement. " * 100)
        w.show()
        self.app.processEvents()
        self.assertEqual((w.width(), w.height()), (1280, 800))
        self.assertTrue(w.stop_button.isVisible())
        self.assertTrue(w.camera.ptz_verification.isVisible())
        self.assertIn("unverified on hardware", w.camera.ptz_verification.text())
