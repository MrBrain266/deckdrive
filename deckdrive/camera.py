"""Tapo preview and camera-only controls, with separate local login storage."""
import json
import os
from pathlib import Path
import time
from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (QFrame, QLabel, QVBoxLayout, QHBoxLayout, QPushButton,
    QDialog, QFormLayout, QLineEdit, QComboBox, QDialogButtonBox, QWidget, QSizePolicy,
    QPlainTextEdit)

from .camera_backend import CameraConfig, CameraSession, QUALITY, FAILED, MISSING_BACKEND, ENDED
from .camera_storage import CameraStorage, StorageError
from .camera_ptz import PtzWorker, PtzInput, camera_inputs
from .camera_link import PingMonitor


class VideoView(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.message = "No camera connected"
        self.pressed = False
        self.link_overlay = True
        self.link_text = "Ping: unavailable\nLoss: unavailable"
        self.frame_text = ""
        self.fit_to_view = False
        self.safety_overlay = None
        self.setToolTip("Tap video to expand or restore the camera view")
        self.setAccessibleName("Camera video; tap to expand or restore")
        self.setMinimumSize(160, 80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def clear(self, message):
        self.image = QImage()
        self.message = message
        self.frame_text = ""
        self.update()

    def resizeEvent(self, event):
        if self.safety_overlay:
            self.safety_overlay.setGeometry(12, self.height() - 76, self.width() - 24, 64)
        super().resizeEvent(event)

    def mousePressEvent(self, event):
        self.pressed = event.button() == Qt.MouseButton.LeftButton
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.pressed and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        self.pressed = False
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), "#080f17")
        if not self.image.isNull():
            size = self.image.size()
            if self.fit_to_view:
                size = size.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = self.rect()
            target.setSize(size)
            target.moveCenter(self.rect().center())
            painter.drawImage(target, self.image)
        else:
            painter.setPen("#a8bdce")
            painter.drawText(self.rect().adjusted(8, 4, -8, -4),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
        if self.link_overlay:
            text = self.link_text
            bounds = painter.fontMetrics().boundingRect(self.rect(), Qt.TextFlag.TextExpandTabs, text)
            bounds.moveTopRight(self.rect().topRight())
            bounds.translate(-8, 8)
            painter.fillRect(bounds.adjusted(-4, -2, 4, 2), "#080f17")
            painter.setPen("#ffffff")
            painter.drawText(bounds, Qt.AlignmentFlag.AlignRight, text)
        if self.frame_text:
            bounds = painter.fontMetrics().boundingRect(self.frame_text)
            bounds.moveTopLeft(self.rect().topLeft())
            bounds.translate(8, 8)
            painter.fillRect(bounds.adjusted(-4, -2, 4, 2), "#080f17")
            painter.setPen("#ffffff")
            painter.drawText(bounds, Qt.AlignmentFlag.AlignLeft, self.frame_text)


class CameraDialog(QDialog):
    def __init__(self, parent, host="", stream="stream2", login=("", "")):
        super().__init__(parent)
        self.setWindowTitle("Connect Tapo camera")
        self.setMinimumWidth(540)
        layout = QVBoxLayout(self)
        note = QLabel("In Tapo: Camera settings → Advanced Settings → Camera Account.\n"
            "Use that local account, not your TP-Link sign-in.\n"
            "Find the camera IP under Camera settings → Device Info.\n"
            "The camera and Deck must share a local network; internet is not needed for video.")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.host = QLineEdit(host)
        self.host.setPlaceholderText("Camera IP address")
        self.host.setMaxLength(253)
        self.username = QLineEdit()
        self.username.setMaxLength(128)
        self.password = QLineEdit()
        self.password.setMaxLength(256)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setInputMethodHints(Qt.InputMethodHint.ImhSensitiveData | Qt.InputMethodHint.ImhNoPredictiveText)
        self.username.setText(login[0])
        self.password.setText(login[1])
        self.stream = QComboBox()
        self.stream.addItem("Camera substream (stream2)", "stream2")
        self.stream.addItem("Camera main stream (stream1)", "stream1")
        self.stream.setCurrentIndex(max(0, self.stream.findData(stream)))
        self.stream.setEnabled(False)
        self.stream.setToolTip("Selected by this profile's Camera display quality in Setup")
        for label, field in (("Camera address", self.host), ("Camera username", self.username),
                             ("Camera password", self.password), ("RTSP source", self.stream)):
            form.addRow(label, field)
        layout.addLayout(form)
        storage_note = QLabel("Address, username and password are saved in separate local files.\n"
                               "Password permissions are 0600 on Linux. Forget camera login removes the account.\n"
                               "Credential storage and Deck D-pad/X remain unverified on hardware.")
        storage_note.setWordWrap(True)
        layout.addWidget(storage_note)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Connect camera")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def config(self):
        return CameraConfig(self.host.text().strip(), self.username.text(), self.password.text(), self.stream.currentData())

    def accept(self):
        try:
            self.config().validate()
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        super().accept()


class CameraPane(QFrame):
    safety_requested = Signal(str)
    video_lost = Signal(str)
    fullscreen_requested = Signal()

    def __init__(self, settings_path=None, session_factory=CameraSession):
        super().__init__()
        self.settings_path = Path(settings_path) if settings_path else None
        self.storage = CameraStorage(self.settings_path.parent) if self.settings_path else None
        self.ptz_factory = PtzWorker
        self.ptz = None
        self.retiring_ptz = []
        self.ptz_input = PtzInput()
        self.ptz_verified = False
        self.storage_error = ""
        self.quality = "standard"
        self.robot_host = None
        self.ping = None
        self.fps_started = time.monotonic()
        self.fps_frames = 0
        self.display_fps = 0.0
        self.session_factory = session_factory
        self.session = None
        self.active_config = None
        self.retry_at = None
        self.reconnecting = False
        self.retiring = []
        self.sequence = 0
        self.last_frame = None
        self.started = None
        self.saved_host = ""
        self.saved_stream = "stream2"
        self.load_settings()
        self.setObjectName("camera")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        row = QHBoxLayout()
        self.status = QLabel("CAMERA • disconnected")
        row.addWidget(self.status, 1)
        self.expand_button = QPushButton("Expand")
        self.expand_button.clicked.connect(self.fullscreen_requested.emit)
        row.addWidget(self.expand_button)
        self.setup_button = QPushButton("Camera setup")
        self.setup_button.clicked.connect(self.open_setup)
        row.addWidget(self.setup_button)
        self.disconnect_button = QPushButton("Disconnect")
        self.disconnect_button.setEnabled(False)
        self.disconnect_button.clicked.connect(self.disconnect_camera)
        row.addWidget(self.disconnect_button)
        layout.addLayout(row)
        self.view = VideoView()
        self.view.clicked.connect(self.fullscreen_requested.emit)
        layout.addWidget(self.view, 1)
        controls = QHBoxLayout()
        self.rest_button = QPushButton("Set rest")
        self.rest_button.clicked.connect(self.set_rest)
        controls.addWidget(self.rest_button)
        self.forget_button = QPushButton("Forget camera login")
        self.forget_button.clicked.connect(self.forget_login)
        controls.addWidget(self.forget_button)
        self.ptz_verification = QLabel("PAN/TILT • unverified on hardware\nDeck D-pad/X and credential storage: unverified on hardware")
        self.ptz_verification.setWordWrap(True)
        controls.insertWidget(0, self.ptz_verification, 1)
        layout.addLayout(controls)
        self.ptz_status = QPlainTextEdit("D-pad holds / X recalls local rest. Learn X in Controls → Live input map.")
        self.ptz_status.setReadOnly(True)
        self.ptz_status.setAccessibleName("Camera movement status and errors")
        self.ptz_status.setFixedHeight(48)
        layout.addWidget(self.ptz_status)
        self.timer = QTimer(self)
        self.timer.setInterval(67)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    def display_settings(self, overlay, quality, robot_host=None):
        self.view.link_overlay = overlay
        self.view.update()
        self.quality = quality  # Active decoder changes only on the next connection attempt.
        if self.ping and (not overlay or self.ping.host != robot_host):
            self.ping.close()
            self.ping = None
        self.robot_host = robot_host
        self.view.link_text = "Ping: unavailable\nLoss: unavailable"

    def update_link(self):
        if self.view.link_overlay and self.robot_host and self.active_config:
            if self.ping is None:
                self.ping = PingMonitor(self.robot_host)
            self.view.link_text = f"Ping: {self.ping.text()}\nLoss: unavailable"
            self.view.update()

    def load_settings(self):
        if self.settings_path:
            try:
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                host = data.get("host", "")
                stream = data.get("stream", "stream2")
                CameraConfig(host, "validation", "validation", stream).validate()
                self.saved_host, self.saved_stream = host, stream
            except (OSError, ValueError, TypeError, AttributeError):
                pass

    def save_settings(self, config):
        self.saved_host, self.saved_stream = config.host.strip(), config.stream
        if self.settings_path:
            try:
                self.settings_path.parent.mkdir(parents=True, exist_ok=True)
                temp = self.settings_path.with_suffix(".tmp")
                temp.write_text(json.dumps({"host": self.saved_host, "stream": self.saved_stream}), encoding="utf-8")
                os.replace(temp, self.settings_path)
            except OSError:
                return False
        return True

    def open_setup(self):
        self.safety_requested.emit("Camera setup — live UDP disabled")
        self.stop_session()
        self.status.setText("CAMERA • disconnected")
        self.view.clear("Enter your camera's local account to connect")
        login = ("", "")
        storage_error = ""
        if self.storage:
            try:
                login = self.storage.load_login()
            except StorageError as exc:
                storage_error = str(exc)
        dialog = CameraDialog(self, self.saved_host, "stream2" if self.quality == "standard" else "stream1", login)
        dialog.error.setText(storage_error)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.connect_camera(dialog.config())
        dialog.password.clear()
        dialog.username.clear()
        dialog.deleteLater()

    def stop_session(self, *, cancel=True):
        self.stop_ptz()
        if self.ptz:
            self.ptz.close()
            self.retiring_ptz.append(self.ptz)
            self.ptz = None
        self.ptz_verified = False
        if hasattr(self, "ptz_verification"):
            self.ptz_verification.setText("PAN/TILT • unverified on hardware\nDeck D-pad/X and credential storage: unverified on hardware")
        if self.session:
            self.session.close()
            self.retiring.append(self.session)
            self.session = None
        self.sequence, self.last_frame, self.started = 0, None, None
        if cancel:
            if self.ping:
                self.ping.close()
                self.ping = None
            self.view.link_text = "Ping: unavailable\nLoss: unavailable"
            self.active_config = None
            self.retry_at = None
            self.reconnecting = False
        self.disconnect_button.setEnabled(self.active_config is not None)

    def connect_camera(self, config):
        self.safety_requested.emit("Camera connection changed — live UDP disabled")
        self.stop_session()
        try:
            config.validate()
        except ValueError:
            self.status.setText("CAMERA • invalid settings")
            self.view.clear("Check the camera address/account and video quality.")
            return
        self.active_config = config
        saved = self.save_settings(config)
        self.storage_error = ""
        if self.storage:
            try:
                self.storage.save_login(config.username, config.password)
            except StorageError as exc:
                self.storage_error = str(exc)
                self.ptz_status.setPlainText(self.storage_error)
        self.start_attempt()
        if not saved:
            self.status.setText(self.status.text() + " • address not saved")

    def start_attempt(self):
        self.retry_at = None
        self.disconnect_button.setEnabled(True)
        try:
            self.active_config = replace(self.active_config, quality=self.quality,
                                         stream="stream2" if self.quality == "standard" else "stream1")
            self.timer.setInterval(round(1000 / QUALITY[self.quality][2]))
            self.fps_started, self.fps_frames, self.display_fps = time.monotonic(), 0, 0.0
            self.session = self.session_factory()
            self.session.start(self.active_config)
        except Exception:
            self.fail("Check the camera address/account and installed camera dependency.")
            return
        self.started = time.monotonic()
        self.status.setText("CAMERA • reconnecting" if self.reconnecting else "CAMERA • connecting")
        self.view.clear("Reconnecting to local video…" if self.reconnecting else "Connecting to local video…")

    def awaiting_video(self):
        return self.active_config is not None and (
            self.last_frame is None or time.monotonic() - self.last_frame > 1.0)

    def disconnect_camera(self):
        self.safety_requested.emit("Camera disconnected — live UDP disabled")
        self.stop_session()
        self.status.setText("CAMERA • disconnected")
        self.view.clear("No camera connected")

    def fail(self, message):
        self.video_lost.emit("Camera video unavailable — disarmed; reconnecting")
        self.stop_session(cancel=False)
        self.reconnecting = True
        self.retry_at = time.monotonic() + 3.0
        self.status.setText("CAMERA • reconnecting")
        self.view.clear(message + "\nRetrying in 3 seconds. Disconnect cancels retries.")

    def poll(self):
        self.update_link()
        self.poll_ptz()
        self.retiring = [session for session in self.retiring if not session.reap()]
        now = time.monotonic()
        if not self.session:
            if self.retry_at is not None and now >= self.retry_at and not self.retiring:
                self.start_attempt()
            return
        state = self.session.mailbox.status.value
        if state == MISSING_BACKEND:
            self.fail("Camera playback needs the updated app dependencies. See README → Camera setup.")
            return
        if state in (FAILED, ENDED) or self.session.finished():
            self.fail("Stream ended or could not connect. Check the local network and Camera Account.")
            return
        # A UI stall must not conceal an earlier gap in displayed video.
        if self.last_frame is not None and now - self.last_frame > 1.0:
            self.fail("No fresh decoded frame for over one second. Previous image hidden.")
            return
        frame = self.session.mailbox.read(self.sequence)
        if frame:
            sequence, timestamp, width, height, pixels = frame
            if now - timestamp > 1.0:
                self.fail("Video stalled. Previous image hidden.")
                return
            self.sequence, self.last_frame = sequence, timestamp
            self.reconnecting = False
            self.view.image = QImage(pixels, width, height, width * 3, QImage.Format.Format_RGB888).copy()
            self.view.update()
            self.fps_frames += 1
            if now - self.fps_started >= 1:
                self.display_fps = self.fps_frames / (now - self.fps_started)
                self.fps_started, self.fps_frames = now, 0
            self.status.setText(f"CAMERA • decoded {width}×{height} • {self.display_fps:.1f} display fps\n"
                                "delay unmeasured • unverified on hardware")
            self.view.frame_text = f"Decoded {width}×{height} • {self.display_fps:.1f} fps • unverified on hardware"
        elif self.last_frame is None and now - self.started > 8.0:
            self.fail("No video received. Check the local network, address and Camera Account.")

    def shutdown(self):
        self.timer.stop()
        self.stop_session()
        for session in self.retiring:
            session.reap()
        for worker in self.retiring_ptz:
            worker.thread.join(timeout=3)
            if worker.thread.is_alive():
                self.ptz_status.setPlainText("PTZ shutdown timed out; camera Stop unconfirmed.")
        self.view.clear("Camera stopped")

    def stop_ptz(self):
        self.ptz_input.stop(self.ptz)

    def ensure_ptz(self):
        if not self.active_config or self.awaiting_video() or not self.storage:
            return False
        # Never let a retired connection send a late Stop into a new movement.
        if any(worker.thread.is_alive() for worker in self.retiring_ptz):
            return False
        if self.ptz is None:
            self.ptz = self.ptz_factory(self.active_config, self.storage)
        return True

    def camera_input(self, hats, buttons, mapping, stop_button, allowed):
        self.poll_ptz()
        try:
            direction, x = camera_inputs(hats, buttons, mapping, stop_button)
        except ValueError as exc:
            self.stop_ptz()
            self.ptz_status.setPlainText(str(exc))
            return
        allowed = allowed and self.active_config is not None and not self.awaiting_video()
        if allowed and (direction != (0, 0) or x):
            allowed = self.ensure_ptz()
        self.ptz_input.feed(self.ptz, direction, x, allowed)

    def set_rest(self):
        self.stop_ptz()
        if self.ensure_ptz():
            self.ptz.failed = False
            self.ptz.request("save")
        else:
            self.ptz_status.setPlainText("Set rest needs a connected camera with fresh video.")

    def forget_login(self):
        self.disconnect_camera()
        try:
            if self.storage:
                self.storage.forget()
            self.ptz_status.setPlainText("Camera login forgotten; address and local rest retained.")
        except StorageError as exc:
            self.ptz_status.setPlainText(str(exc))

    def poll_ptz(self):
        for worker in [*self.retiring_ptz, *([self.ptz] if self.ptz else [])]:
            result = worker.take_result()
            if result:
                kind, message = result
                if kind == "error":
                    self.stop_ptz()
                if worker is self.ptz and kind == "verified":
                    self.ptz_verified = True
                label = "unverified on hardware"
                self.ptz_verification.setText(f"PAN/TILT • {label}\nDeck D-pad/X and credential storage: unverified on hardware")
                self.ptz_status.setPlainText(message + ("\n" + self.storage_error if self.storage_error else ""))
        self.retiring_ptz = [worker for worker in self.retiring_ptz if worker.thread.is_alive()]
