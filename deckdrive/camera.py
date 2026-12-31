"""Tapo camera setup and bounded live preview; credentials remain session-only."""
import json
import os
from pathlib import Path
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (QFrame, QLabel, QVBoxLayout, QHBoxLayout, QPushButton,
    QDialog, QFormLayout, QLineEdit, QComboBox, QDialogButtonBox, QWidget, QSizePolicy)

from .camera_backend import CameraConfig, CameraSession, FAILED, MISSING_BACKEND, ENDED


class VideoView(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.message = "No camera connected"
        self.pressed = False
        self.setToolTip("Tap video to expand or restore the camera view")
        self.setAccessibleName("Camera video; tap to expand or restore")
        self.setMinimumSize(160, 80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def clear(self, message):
        self.image = QImage()
        self.message = message
        self.update()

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
            size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = self.rect()
            target.setSize(size)
            target.moveCenter(self.rect().center())
            painter.drawImage(target, self.image)
        else:
            painter.setPen("#a8bdce")
            painter.drawText(self.rect().adjusted(8, 4, -8, -4),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)


class CameraDialog(QDialog):
    def __init__(self, parent, host="", stream="stream2"):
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
        self.stream = QComboBox()
        self.stream.addItem("Standard • recommended first", "stream2")
        self.stream.addItem("High quality • more network load", "stream1")
        self.stream.setCurrentIndex(max(0, self.stream.findData(stream)))
        for label, field in (("Camera address", self.host), ("Camera username", self.username),
                             ("Camera password", self.password), ("Video quality", self.stream)):
            form.addRow(label, field)
        layout.addLayout(form)
        layout.addWidget(QLabel("Only the address and quality are saved on this device.\n"
                               "The account stays in memory for automatic retries until you disconnect."))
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
        self.timer = QTimer(self)
        self.timer.setInterval(67)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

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
        dialog = CameraDialog(self, self.saved_host, self.saved_stream)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.connect_camera(dialog.config())
        dialog.password.clear()
        dialog.username.clear()
        dialog.deleteLater()

    def stop_session(self, *, cancel=True):
        if self.session:
            self.session.close()
            self.retiring.append(self.session)
            self.session = None
        self.sequence, self.last_frame, self.started = 0, None, None
        if cancel:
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
        self.start_attempt()
        if not saved:
            self.status.setText(self.status.text() + " • address not saved")

    def start_attempt(self):
        self.retry_at = None
        self.disconnect_button.setEnabled(True)
        try:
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
            self.status.setText("CAMERA • receiving video • delay unmeasured")
        elif self.last_frame is None and now - self.started > 8.0:
            self.fail("No video received. Check the local network, address and Camera Account.")

    def shutdown(self):
        self.timer.stop()
        self.stop_session()
        for session in self.retiring:
            session.reap()
        self.view.clear("Camera stopped")
