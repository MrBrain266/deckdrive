"""Real RTSP/TCP decode against a synthetic localhost camera, never robot hardware."""
from fractions import Fraction
import re
import socket
import struct
import threading
import time
import unittest

import av
from deckdrive.camera_backend import CameraConfig, CameraSession
import test_gui


class LocalCamera:
    def __init__(self, width=320, height=180, fps=15):
        self.width, self.height, self.fps = width, height, fps
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        self.server.listen(1)
        self.server.settimeout(0.2)
        self.stopped = threading.Event()
        self.pause = threading.Event()
        self.client = None
        self.error = None
        self.thread = threading.Thread(target=self.serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stopped.set()
        if self.client:
            self.client.close()
        self.server.close()
        self.thread.join(2)

    def serve(self):
        try:
            while not self.stopped.is_set():
                try:
                    self.client, _ = self.server.accept()
                    break
                except socket.timeout:
                    pass
            if self.stopped.is_set():
                return
            self.client.settimeout(2)
            reader = self.client.makefile("rb")
            while not self.stopped.is_set():
                request = reader.readline().decode("ascii")
                if not request:
                    return
                headers = {}
                while True:
                    line = reader.readline().decode("ascii").strip()
                    if not line:
                        break
                    key, value = line.split(":", 1)
                    headers[key.lower()] = value.strip()
                method = request.split()[0]
                body = b""
                extra = ""
                if method == "OPTIONS":
                    extra = "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n"
                elif method == "DESCRIBE":
                    body = ("v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=Local test\r\n"
                        "c=IN IP4 127.0.0.1\r\nt=0 0\r\na=control:*\r\n"
                        "m=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\n"
                        "a=fmtp:96 packetization-mode=1\r\na=control:trackID=0\r\n").encode()
                    extra = f"Content-Type: application/sdp\r\nContent-Base: rtsp://127.0.0.1:{self.port}/stream2/\r\n"
                elif method == "SETUP":
                    extra = "Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\nSession: 12345\r\n"
                elif method == "PLAY":
                    extra = "Session: 12345\r\nRange: npt=0.000-\r\n"
                response = (f"RTSP/1.0 200 OK\r\nCSeq: {headers['cseq']}\r\n"
                            f"{extra}Content-Length: {len(body)}\r\n\r\n").encode() + body
                self.client.sendall(response)
                if method == "PLAY":
                    self.send_video()
                    return
        except OSError:
            pass  # Client cancellation is expected in lifecycle tests.
        except Exception as exc:
            self.error = type(exc).__name__

    def send_video(self):
        encoder = av.CodecContext.create("libx264", "w")
        encoder.width, encoder.height = self.width, self.height
        encoder.pix_fmt = "yuv420p"
        encoder.time_base = Fraction(1, self.fps)
        encoder.framerate = Fraction(self.fps, 1)
        encoder.options = {"preset": "ultrafast", "tune": "zerolatency", "x264-params": "keyint=15:repeat-headers=1"}
        sequence = 0
        for index in range(300):
            if self.stopped.is_set():
                return
            if self.pause.is_set():
                self.stopped.wait(.05)
                continue
            frame = av.VideoFrame(self.width, self.height, "yuv420p")
            # Synthetic moving brightness, no media or camera footage.
            for plane, value in zip(frame.planes, (60 + index % 140, 100, 170)):
                plane.update(bytes([value]) * plane.buffer_size)
            frame.pts = index
            for packet in encoder.encode(frame):
                units = [nal for nal in re.split(b"\x00\x00\x00?\x01", bytes(packet)) if nal]
                for nal_index, nal in enumerate(units):
                    payloads = [nal]
                    if len(nal) > 1200:
                        fragments = [nal[i:i + 1198] for i in range(1, len(nal), 1198)]
                        payloads = [bytes([(nal[0] & 0xe0) | 28,
                            (nal[0] & 31) | (128 if i == 0 else 0) | (64 if i == len(fragments)-1 else 0)]) + part
                            for i, part in enumerate(fragments)]
                    for i, payload in enumerate(payloads):
                        marker = nal_index == len(units)-1 and i == len(payloads)-1
                        rtp = struct.pack("!BBHII", 128, 96 | (128 if marker else 0), sequence % 65536, index * (90000 // self.fps), 123) + payload
                        sequence += 1
                        self.client.sendall(b"$\x00" + struct.pack("!H", len(rtp)) + rtp)
            self.stopped.wait(1 / self.fps)


class LocalStreamTests(unittest.TestCase):
    setUpClass = classmethod(test_gui.GuiTests.setUpClass.__func__)
    setUp = test_gui.GuiTests.setUp
    tearDown = test_gui.GuiTests.tearDown

    def test_nonstandard_real_decode_and_display_fps_with_control_timer(self):
        w = self.window
        ticks = []
        w.timer.timeout.connect(lambda: ticks.append(time.monotonic()))
        w.timer.start(50)
        for quality, size in (("medium", (960, 540)), ("higher", (1280, 720)), ("1080p", (1920, 1080))):
            with self.subTest(quality=quality), LocalCamera(1920, 1080, 30) as camera:
                ticks.clear()
                w.camera.display_settings(True, quality)
                w.camera.connect_camera(CameraConfig("127.0.0.1", "test", "test", port=camera.port))
                deadline = time.monotonic() + 7
                while w.camera.display_fps == 0 and w.camera.session and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.005)
                self.assertEqual(w.camera.view.image.size().toTuple(), size)
                self.assertGreater(w.camera.display_fps, 0)
                self.assertIn("fps", w.camera.view.frame_text)
                self.assertGreater(len(ticks), 5)
                self.assertIsNone(w.transport)
                self.assertFalse(w.drive.armed)
                self.assertEqual(w.drive.output, (0, 0))
                w.camera.disconnect_camera()
                self.assertIsNone(camera.error)

    def test_real_decode_keeps_control_timer_running_and_stall_disarms(self):
        w = self.window
        with LocalCamera(1280, 720, 30) as camera:
            w.camera.connect_camera(CameraConfig("127.0.0.1", "test", "test", port=camera.port))
            session = w.camera.session
            ticks = []
            w.timer.timeout.connect(lambda: ticks.append(time.monotonic()))
            w.timer.start(50)
            deadline = time.monotonic() + 7
            while w.camera.view.image.isNull() and w.camera.session and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.005)
            self.assertFalse(w.camera.view.image.isNull(), w.camera.view.message)
            self.assertGreater(len(ticks), 5)
            self.assertEqual(w.camera.view.image.size().toTuple(), (1280, 720))
            w.toggle_network()
            transport = w.transport
            camera.pause.set()
            deadline = time.monotonic() + 5
            while w.camera.session and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.005)
            self.assertIsNone(w.camera.session)
            self.assertTrue(w.camera.view.image.isNull())
            self.assertFalse(transport.closed)
            count = len(transport.sent)
            deadline = time.monotonic() + .3
            while time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.005)
            self.assertGreaterEqual(len(transport.sent) - count, 4)
            self.assertTrue(all(packet == (0, 0) for packet in transport.sent[count:]))
            self.assertFalse(w.drive.armed)
            deadline = time.monotonic() + 2
            while not session.finished() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(session.finished())
            self.assertIsNone(camera.error)
