import argparse
from pathlib import Path
import signal
import sys
import time
from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, QStandardPaths
from PySide6.QtGui import QKeySequence, QShortcut, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QComboBox, QProgressBar, QTabWidget,
    QFormLayout, QDoubleSpinBox, QSpinBox, QCheckBox, QLineEdit, QInputDialog,
    QMessageBox, QScrollArea, QAbstractSpinBox, QFrame)
from .core import Drive, Profiles, Profile, Calibration, MINIMUM_FIELDS, encode_packet, usable_output
from .transport import UdpTransport
from .inputs import Joystick
from .camera import CameraPane
from .presets import PRESETS, make_preset

from .presentation import STYLE, build_settings, refresh_names, card, label, HoldCue
from .input_map import InputMap, InputDialog as LiveInputDialog
from .wiring_ui import WiringDialog



class HoldButton(QPushButton):
    """Dragging outside releases; dragging back inside cannot restart a test."""
    def mouseMoveEvent(self, event):
        if self.isDown() and not self.rect().contains(event.position().toPoint()):
            self.setDown(False)
            self.released.emit()
        event.accept()


class Window(QMainWindow):
    def __init__(self, *, preview=False, profile_path=None):
        super().__init__()
        self.preview_only = preview
        self.store = Profiles(profile_path)
        self.profile = self.store.profiles[self.store.selected]
        self.drive = Drive(self.profile)
        self.calibration = Calibration()
        self.transport = None
        self.input = Joystick()
        self.input_map = InputMap(self.store.path.with_name("controller-labels.json"))
        self.input_dialog = None
        self.closed = False
        self.input_ok = False
        self.last_send = None
        self.setWindowTitle("DeckDrive • Robot control")
        logo_path = str(Path(__file__).parent / "assets" / "deckdrive-logo.png")
        self.setWindowIcon(QIcon(logo_path))
        self.resize(1280, 800)
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        self.normal_content = QWidget()
        outer.addWidget(self.normal_content)
        layout = QVBoxLayout(self.normal_content)
        header = QHBoxLayout()
        self.header_layout = header
        logo = QLabel()
        logo.setPixmap(QPixmap(logo_path).scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        title = QLabel("DeckDrive")
        title.setObjectName("title")
        header.addWidget(title)
        self.profile_badge = QLabel(self.store.selected)
        self.profile_badge.setObjectName("muted")
        self.profile_badge.setMaximumWidth(350)
        header.addWidget(self.profile_badge)
        header.addStretch()
        help_button = QPushButton("Getting started")
        help_button.clicked.connect(self.show_getting_started)
        header.addWidget(help_button)
        self.arm_badge = QLabel("DISARMED")
        self.arm_badge.setObjectName("badge")
        header.addWidget(self.arm_badge)
        self.mode = QLabel("PREVIEW • network off")
        header.addWidget(self.mode)
        layout.addLayout(header)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        dashboard = QWidget()
        dash = QVBoxLayout(dashboard)
        self.tabs.addTab(dashboard, "Drive")
        self.drive_intro = label("New here? Select a controller below, then check its inputs in Controls.\n"
            "Robot holds motor settings; Calibration helps find when they begin turning. Start in preview before driving.")
        dash.addWidget(self.drive_intro)
        self.camera = CameraPane(self.store.path.with_name("camera.json"))
        self.camera.display_settings(self.profile.link_overlay, self.profile.camera_quality,
                                     None if self.preview_only else self.profile.host)
        self.camera.safety_requested.connect(self.camera_changed)
        self.camera.video_lost.connect(self.stop)
        self.camera.fullscreen_requested.connect(self.toggle_camera_fullscreen)
        self.camera_fullscreen = False
        dash.addWidget(self.camera, 1)
        self.drive_details = QWidget()
        details = QVBoxLayout(self.drive_details)
        details.setContentsMargins(0, 0, 0, 0)
        dash.addWidget(self.drive_details)
        self.connection = QLabel("Robot reception: unknown • legacy UDP has no acknowledgement")
        self.connection.setWordWrap(True)
        details.addWidget(self.connection)
        row = QHBoxLayout()
        self.meters = []
        self.command_labels = []
        self.motor_titles = []
        for side in ("LEFT", "RIGHT"):
            col = QVBoxLayout()
            motor_title = QLabel(getattr(self.profile, side.lower() + "_label"))
            motor_title.setStyleSheet("font-size: 19px; font-weight: bold; color: #66d9d0")
            self.motor_titles.append(motor_title)
            col.addWidget(motor_title)
            col.addWidget(QLabel("Usable drive • not measured speed"))
            meter = QProgressBar()
            meter.setRange(0, 100)
            meter.setValue(0)
            meter.setFormat("0% • neutral")
            col.addWidget(meter)
            command_label = QLabel("Actual command: 0.00% • neutral")
            col.addWidget(command_label)
            self.command_labels.append(command_label)
            row.addLayout(col)
            self.meters.append(meter)
        details.addLayout(row)
        self.raw = QLabel("Controller: none selected")
        self.raw.setWordWrap(True)
        self.diagnostics = QCheckBox("Show controller diagnostics")
        self.diagnostics.toggled.connect(self.raw.setVisible)
        details.addWidget(self.diagnostics)
        self.raw.hide()
        details.addWidget(self.raw)
        controls = QHBoxLayout()
        self.devices = QComboBox()
        controls.addWidget(self.devices, 1)
        refresh = QPushButton("Refresh controllers")
        refresh.clicked.connect(self.refresh_devices)
        controls.addWidget(refresh)
        details.addLayout(controls)
        self.devices.currentIndexChanged.connect(self.select_device)
        self.make_settings()
        self.make_calibration()
        layout.addWidget(self.settings_message)
        self.state = QLabel(self.drive.reason)
        self.state.setObjectName("state")
        self.state.setWordWrap(True)
        layout.addWidget(self.state)
        actions = QHBoxLayout()
        self.actions_layout = actions
        self.arm_button = QPushButton("Arm preview")
        self.arm_button.setObjectName("arm")
        self.arm_button.clicked.connect(self.arm)
        actions.addWidget(self.arm_button)
        self.stop_button = QPushButton("E-STOP  •  Esc / Space")
        self.stop_button.setObjectName("stop")
        self.stop_button.clicked.connect(lambda: self.stop("E-STOP — center sticks, then re-arm"))
        actions.addWidget(self.stop_button, 2)
        layout.addLayout(actions)
        self.camera.view.safety_overlay = QFrame(self.camera.view)
        self.camera.view.safety_overlay.setStyleSheet(
            'QFrame { background: rgba(8, 15, 23, 210); border-radius: 8px; }'
            'QFrame:hover { background: rgba(8, 15, 23, 245); }')
        self.camera.safety_layout = QHBoxLayout(self.camera.view.safety_overlay)
        self.camera.view.safety_overlay.hide()
        self.shortcuts = []
        for key in ("Escape", "Space"):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda: self.stop("E-STOP — center sticks, then re-arm"))
            self.shortcuts.append(shortcut)
        self.tabs.currentChanged.connect(self.page_changed)
        QApplication.instance().applicationStateChanged.connect(self.application_state)
        self.update_motor_names()
        self.refresh_devices()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)  # Preserve the working sender's 20 Hz cadence.
        if self.store.warning:
            QTimer.singleShot(0, lambda: QMessageBox.warning(self, "Profile file", self.store.warning))

    def show_getting_started(self):
        self.stop("Getting started — disarmed")
        QMessageBox.information(self, "Welcome to DeckDrive",
            "DeckDrive sends your controller inputs to your robot. It cannot measure motor motion.\n\n"
            "1. DRIVE: select your controller. In preview, no commands reach the robot.\n"
            "2. CONTROLS: check stick directions and the E-stop button. ROBOT: name your motors and set limits.\n"
            "3. SETUP: save a profile. For live use, join the robot Wi-Fi and enable live UDP here. Sending does not confirm reception.\n"
            "4. CALIBRATION: with the robot secured, find and test the smallest command that starts each direction.\n"
            "5. DRIVE: center the sticks, then arm when ready. E-stop commands neutral and requires re-arming.\n\n"
            "Keep a physical power disconnect accessible. Opening help disarms; close it before returning to driving.")

    def open_wiring(self):
        self.disable_network()
        self.stop("Wiring editor — live UDP disabled")
        WiringDialog(self).exec()

    def camera_changed(self, reason):
        self.disable_network()
        self.stop(reason)

    def toggle_camera_fullscreen(self):
        if self.tabs.currentIndex() == 0:
            self.set_camera_fullscreen(not self.camera_fullscreen)

    def set_camera_fullscreen(self, expanded):
        if expanded == self.camera_fullscreen:
            return
        # Reparent only presentation widgets; keep the same page and safety actions.
        self.camera_fullscreen = expanded
        view = self.camera.view
        view.fit_to_view = expanded
        view.update()
        if expanded:
            view.setParent(self.centralWidget())
            self.camera.safety_layout.addWidget(self.arm_badge)
            self.camera.safety_layout.addWidget(self.stop_button, 1)
            self.normal_content.hide()
            view.setGeometry(self.centralWidget().rect())
            view.safety_overlay.show()
            view.show()
            view.raise_()
        else:
            view.safety_overlay.hide()
            self.header_layout.insertWidget(self.header_layout.indexOf(self.mode), self.arm_badge)
            self.actions_layout.addWidget(self.stop_button, 2)
            self.camera.layout().insertWidget(1, view, 1)
            self.normal_content.show()
            view.show()
        self.arm_badge.show()
        self.arm_badge.setText("CALIBRATING" if self.calibration.running else "ARMED" if self.drive.armed else "DISARMED")
        self.stop_button.show()
        self.camera.expand_button.setText("Restore" if expanded else "Expand")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "camera_fullscreen", False):
            self.camera.view.setGeometry(self.centralWidget().rect())

    def page_changed(self, _):
        if self.camera_fullscreen:
            self.set_camera_fullscreen(False)
        self.stop("Page changed — disarmed")

    def open_input_map(self):
        self.disable_network()
        self.stop("Input monitor — live UDP disabled")
        self.input_dialog = LiveInputDialog(self)
        self.input_dialog.exec()
        self.input_dialog = None

    def make_settings(self):
        build_settings(self)

    def make_calibration(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        box = QVBoxLayout(page)
        box.setSpacing(7)
        header = QHBoxLayout()
        header.addWidget(label("Find when your motors start", "section"))
        box.addLayout(header)
        box.addWidget(label("Find the smallest command that starts movement. Hold to find it, release to stop, then test and save."))
        note = QLabel("Wheels clear • disconnect accessible • controller selected • UDP enabled • sticks centered.\n"
            "All motors on this drive channel move together. Observe motion yourself; release to stop.")
        note.setWordWrap(True)

        self.cal_mode = QComboBox()
        self.cal_mode.addItems(["Manual • adjust one direction", "Full setup • all four directions"])
        header.addWidget(self.cal_mode)
        self.cal_step = QLabel()
        self.cal_step.hide()
        self.cal_progress = QProgressBar()
        self.cal_progress.setRange(0, 4)
        self.cal_progress.setFormat("%v / 4 directions accepted")
        box.addWidget(self.cal_progress)
        self.cal_direction_title = label("", "section")
        box.addWidget(self.cal_direction_title)
        self.cal_channel = QComboBox()
        self.cal_channel.addItems(["Left • forward (+)", "Left • reverse (−)",
                                   "Right • forward (+)", "Right • reverse (−)"])
        box.addWidget(self.cal_channel)
        panels = QHBoxLayout()
        find_card, find_box = card("1  Find the starting point")
        review_card, review_box = card("2  Check your value")
        for panel_layout in (find_box, review_box):
            panel_layout.setContentsMargins(12, 10, 12, 10)
            panel_layout.setSpacing(7)
        find_box.addWidget(label("Hold to increase the command slowly. Release as soon as movement begins."))
        panels.addWidget(find_card, 1)
        panels.addWidget(review_card, 1)
        box.addLayout(panels)
        self.cal_hold = HoldButton("HOLD TO FIND START")
        self.cal_hold.setAutoRepeat(False)
        self.cal_hold.pressed.connect(self.start_calibration)
        self.cal_hold.released.connect(self.release_calibration)
        self.cal_hold.setMinimumHeight(64)
        self.cal_hold.setObjectName("primary")
        hold_row = QHBoxLayout()
        self.cal_cue = HoldCue()
        hold_row.addWidget(self.cal_cue)
        hold_row.addWidget(self.cal_hold, 1)
        find_box.addLayout(hold_row)
        self.cal_reading = QLabel("Output: 0% • test not running")
        self.cal_reading.setWordWrap(True)
        find_box.addWidget(self.cal_reading)
        find_box.addWidget(label("Finding: up to 20 seconds • Maximum command still applies."))
        find_box.addStretch()
        row = QHBoxLayout()
        review_box.addWidget(label("Starting value • 0.32 means a 32% command"))
        self.cal_minus = QPushButton("− 0.01")
        self.cal_value = QDoubleSpinBox()
        self.cal_value.setObjectName("calibrationValue")
        self.cal_value.setStyleSheet("font-size: 38px; font-weight: bold; color: #57e3ce;")
        self.cal_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cal_value.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.cal_value.setDecimals(2)
        self.cal_value.setRange(0, self.profile.speed)
        self.cal_value.setSingleStep(.01)
        self.cal_plus = QPushButton("+ 0.01")
        self.cal_minus.clicked.connect(lambda: self.cal_value.setValue(self.cal_value.value() - .01))
        self.cal_plus.clicked.connect(lambda: self.cal_value.setValue(self.cal_value.value() + .01))
        row.addWidget(self.cal_minus)
        row.addWidget(self.cal_value)
        row.addWidget(self.cal_plus)
        review_box.addLayout(row)
        self.cal_test = HoldButton("HOLD TO TEST VALUE")
        self.cal_test.setAutoRepeat(False)
        self.cal_test.pressed.connect(lambda: self.start_calibration(fixed=True))
        self.cal_test.released.connect(self.release_calibration)
        self.cal_test.setMinimumHeight(52)
        review_box.addWidget(self.cal_test)
        review_box.addWidget(label("Hold to retest. Release to stop (5s max). Adjust with − / +."))
        self.cal_record = QPushButton("Use this value")
        self.cal_record.clicked.connect(self.record_calibration)
        self.cal_record.setObjectName("primary")
        review_box.addWidget(self.cal_record)
        self.cal_values = QLabel()
        self.cal_values.setWordWrap(True)

        self.cal_save = QPushButton("3  Save calibration")
        self.cal_save.clicked.connect(self.save_calibration)

        self.cal_message = QLabel("Find a starting value or enter one manually, then hold to test it.")
        self.cal_message.setWordWrap(True)
        box.addWidget(self.cal_message)
        footer = QHBoxLayout()
        footer.addWidget(self.cal_values, 1)
        footer.addWidget(self.cal_save)
        box.addLayout(footer)
        box.addWidget(note)
        box.addStretch()
        scroll.setWidget(page)
        self.cal_page = self.tabs.addTab(scroll, "Calibration")
        self.cal_completed = set()
        self.cal_mode.currentIndexChanged.connect(self.reset_calibration_sequence)
        self.cal_channel.currentIndexChanged.connect(self.change_calibration_channel)
        self.cal_value.valueChanged.connect(self.review_changed)
        self.reset_calibration_sequence()
        self.refresh_calibration_values()

    def calibration_controls(self):
        running = self.calibration.running
        full = self.cal_mode.currentIndex() == 1
        channel = self.cal_channel.currentIndex()
        self.cal_direction_title.setText(self.cal_channel.currentText())
        self.cal_direction_title.setVisible(full)
        self.cal_channel.setVisible(not full)
        self.cal_progress.setVisible(full)
        self.cal_progress.setValue(len(self.cal_completed))
        self.cal_mode.setEnabled(not running)
        self.cal_channel.setEnabled(not running and not full)
        for widget in (self.cal_value, self.cal_minus, self.cal_plus):
            widget.setEnabled(not running)
        self.cal_hold.setEnabled(not running or self.calibration.fixed_value is None)
        self.cal_test.setEnabled((not running and self.cal_value.value() > 0) or
                                 (running and self.calibration.fixed_value is not None))
        self.cal_record.setEnabled(not running and self.calibration.candidate is not None)
        self.cal_record.setText("Use value & next direction →" if full and channel < 3 else
                                "Use final value" if full else "Use this value")
        self.cal_save.setEnabled(not running and (not full or len(self.cal_completed) == 4))
        self.cal_step.setText(f"Step {channel + 1} of 4 • {len(self.cal_completed)} accepted" if full else
                             "Manual calibration • other minimums stay unchanged")

    def reset_calibration_sequence(self, *_):
        self.stop("Calibration selection changed — neutral")
        self.cal_completed.clear()
        self.cal_channel.blockSignals(True)
        if self.cal_mode.currentIndex() == 1:
            self.cal_channel.setCurrentIndex(0)
        self.cal_channel.blockSignals(False)
        self.change_calibration_channel()

    def change_calibration_channel(self, *_):
        self.stop("Calibration direction changed — neutral")
        self.cal_value.blockSignals(True)
        self.cal_value.setRange(0, self.profile.speed)
        self.cal_value.setValue(self.fields[MINIMUM_FIELDS[self.cal_channel.currentIndex()]].value())
        self.cal_value.blockSignals(False)
        self.cal_message.setText("Start with Hold to find start. Release when you see movement; the captured value appears in the box.")
        self.calibration_controls()

    def review_changed(self, *_):
        self.stop("Review value changed — neutral")
        value = self.cal_value.value()
        channel = self.cal_channel.currentIndex()
        self.cal_completed.discard(channel)
        self.calibration.candidate = (channel, value) if value > 0 else None
        self.cal_message.setText("Value adjusted — not retested. Hold to test; release to stop. Accept only after observing the motor.")
        self.calibration_controls()

    def refresh_calibration_values(self):
        if hasattr(self, "cal_values"):
            self.cal_values.setText("Values to save: " + " | ".join(
                f"{name.replace('_min', '').replace('_', ' ')} {self.fields[name].value() * 100:.0f}%"
                for name in MINIMUM_FIELDS))

    def start_calibration(self, *, fixed=False):
        self.stop("Calibration — normal drive disarmed")
        try:
            if self.camera.awaiting_video():
                raise ValueError("Wait for camera video before starting calibration")
            # Threshold edits can be pending, but all other settings must match.
            pending = self.read_fields()
            if any(getattr(pending, k) != getattr(self.profile, k)
                   for k in pending.__dataclass_fields__ if k not in MINIMUM_FIELDS):
                raise ValueError("Apply other settings before calibration")
            axes, stopped, _, _ = self.input.read(self.profile)
            if (not self.transport or self.preview_only or not self.isActiveWindow()
                    or self.tabs.currentIndex() != self.cal_page or stopped
                    or not all(abs(v) <= self.profile.deadzone for v in axes)):
                raise ValueError("Live UDP, connected controller, centered sticks and released E-stop are required")
            self.cal_completed.discard(self.cal_channel.currentIndex())
            self.calibration.start(time.monotonic(), self.cal_channel.currentIndex(), self.profile.speed,
                                   fixed_value=self.cal_value.value() if fixed else None)
            (self.cal_test if fixed else self.cal_hold).setDown(True)
            self.calibration_controls()
            self.cal_message.setText(self.calibration.reason)
        except Exception as exc:
            self.cal_hold.setDown(False)
            self.cal_test.setDown(False)
            self.calibration_controls()
            self.cal_message.setText(str(exc))

    def release_calibration(self):
        if not self.calibration.running:
            return
        capture = False
        try:
            axes, stopped, _, _ = self.input.read(self.profile)
            capture = (self.isActiveWindow() and not stopped and self.transport is not None
                and 0 <= time.monotonic() - self.calibration.last_tick < .2
                and all(abs(v) <= self.profile.deadzone for v in axes))
        except Exception:
            pass
        self.calibration.stop("Released — neutral", capture=capture)
        self.drive.stop("Calibration released — neutral")
        if self.transport:
            errors = self.transport.neutral()
            if errors:
                self.calibration.candidate = None
                self.cal_message.setText("Neutral send failed — use battery disconnect / onboard watchdog")
        self.cal_hold.setDown(False)
        self.cal_test.setDown(False)
        if self.calibration.candidate:
            self.cal_value.blockSignals(True)
            self.cal_value.setValue(self.calibration.candidate[1])
            self.cal_value.blockSignals(False)
        self.calibration_controls()
        if self.calibration.candidate:
            self.cal_message.setText(f"Released at {self.calibration.candidate[1] * 100:.0f}%. "
                                    "Review, adjust by 0.01, and hold to test again before accepting.")
        self.update_output()

    def record_calibration(self):
        candidate = self.calibration.candidate
        if candidate is None or self.calibration.running:
            return
        channel, value = candidate
        widget = self.fields[MINIMUM_FIELDS[channel]]
        widget.blockSignals(True)
        widget.setValue(value)
        widget.blockSignals(False)
        self.calibration.candidate = None
        self.cal_completed.add(channel)
        self.refresh_calibration_values()
        if self.cal_mode.currentIndex() == 1 and channel < 3:
            self.cal_channel.setCurrentIndex(channel + 1)
        self.calibration_controls()
        self.cal_message.setText("Value accepted; motor stopped. " +
            ("All four ready — apply and save." if len(self.cal_completed) == 4 else
             "Continue with the next direction or save your manual change."))

    def save_calibration(self):
        if self.cal_mode.currentIndex() == 1 and len(self.cal_completed) != 4:
            self.cal_message.setText("Accept all four directions before saving a full calibration.")
            return
        self.stop("Calibration saved — disarmed")
        if self.apply_settings():
            self.store.profiles[self.store.selected] = self.profile
            if self.persist():
                self.cal_message.setText(f"Saved to {self.store.selected}. Enable UDP in Setup and re-arm in Drive to test.")
        else:
            self.cal_message.setText(self.settings_message.text())
        self.refresh_calibration_values()

    def settings_edited(self, *_):
        self.disable_network()
        self.stop("Settings edited — apply before arming")
        self.settings_message.setText("Unsaved changes — click Apply settings")
        self.cal_completed.clear()
        self.calibration_controls()
        self.refresh_calibration_values()

    def read_fields(self):
        data = {"link_overlay": self.profile.link_overlay, "camera_quality": self.profile.camera_quality}
        for key, widget in self.fields.items():
            if isinstance(widget, QCheckBox):
                data[key] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                data[key] = widget.text()
            else:
                data[key] = widget.value()
        return Profile(**data).validate()

    def camera_display_edited(self, *_):
        changes = dict(link_overlay=self.link_overlay.isChecked(), camera_quality=self.camera_quality.currentData())
        self.profile = replace(self.profile, **changes).validate()
        self.drive.profile = self.profile
        # Save only these settings; pending motor edits still require their existing Apply flow.
        self.store.profiles[self.store.selected] = replace(self.store.profiles[self.store.selected], **changes)
        self.camera.display_settings(self.profile.link_overlay, self.profile.camera_quality,
                                     None if self.preview_only else self.profile.host)
        self.persist()

    def apply_settings(self):
        self.disable_network()
        self.stop("Settings applied — center sticks and re-arm")
        try:
            self.profile = self.read_fields()
            self.camera.display_settings(self.profile.link_overlay, self.profile.camera_quality,
                                         None if self.preview_only else self.profile.host)
            self.drive = Drive(self.profile)
            self.update_motor_names()
            self.cal_value.blockSignals(True)
            self.cal_value.setMaximum(self.profile.speed)
            self.cal_value.blockSignals(False)
            self.settings_message.setText(f"Applied. Use Save as… in Setup to keep this profile.")
            return True
        except (ValueError, UnicodeError) as exc:
            self.settings_message.setText(str(exc))
            return False

    def load_profile(self):
        self.disable_network()
        self.stop("Profile changed — disarmed")
        self.store.selected = self.profile_names.currentText()
        self.profile = self.store.profiles[self.store.selected]
        for widget in (self.link_overlay, self.camera_quality):
            widget.blockSignals(True)
        self.link_overlay.setChecked(self.profile.link_overlay)
        self.camera_quality.setCurrentIndex(self.camera_quality.findData(self.profile.camera_quality))
        for widget in (self.link_overlay, self.camera_quality):
            widget.blockSignals(False)
        self.camera.display_settings(self.profile.link_overlay, self.profile.camera_quality,
                                     None if self.preview_only else self.profile.host)
        for key, widget in self.fields.items():
            value = getattr(self.profile, key)
            widget.blockSignals(True)
            if isinstance(widget, QCheckBox):
                widget.setChecked(value)
            elif isinstance(widget, QLineEdit):
                widget.setText(value)
            else:
                widget.setValue(value)
            widget.blockSignals(False)
        self.apply_settings()
        self.reset_calibration_sequence()
        self.persist()
        self.refresh_calibration_values()

    def update_motor_names(self):
        refresh_names(self)
        for i, side in enumerate(("left", "right")):
            name = getattr(self.profile, side + "_label")
            self.motor_titles[i].setText(name)
            self.cal_channel.setItemText(i * 2, f"Output {i + 1}: {name} • forward (+)")
            self.cal_channel.setItemText(i * 2 + 1, f"Output {i + 1}: {name} • reverse (−)")

    def create_preset(self):
        self.disable_network()
        self.stop("New preset — disarmed")
        index = self.preset_names.currentIndex()
        try:
            profile = make_preset(index, self.read_fields())
        except ValueError as exc:
            self.settings_message.setText(str(exc))
            return
        base = PRESETS[index].name
        name, suffix = base, 2
        while name in self.store.profiles:
            name = f"{base} ({suffix})"
            suffix += 1
        self.store.profiles[name] = profile
        self.profile_names.addItem(name)
        self.profile_names.setCurrentText(name)
        self.load_profile()
        self.settings_message.setText(f"Created {name}. Check mappings and calibrate; minimums start at zero.")

    def persist(self):
        try:
            # Do not overwrite an unreadable existing file silently.
            if self.store.warning and self.store.path.exists():
                backup = self.store.path.with_name(f"profiles.unreadable-{time.time_ns()}.json")
                self.store.path.rename(backup)
                self.store.warning = ""
            self.store.save()
            return True
        except OSError as exc:
            QMessageBox.warning(self, "Could not save", str(exc))
            return False

    def save_profile(self):
        if not self.apply_settings():
            return
        name, ok = QInputDialog.getText(self, "Save profile", "Profile name", text=self.store.selected)
        name = name.strip()
        if not ok or not name:
            return
        if len(name) > 80:
            self.settings_message.setText("Use a name of 80 characters or fewer")
            return
        self.store.profiles[name] = self.profile
        self.store.selected = name
        if self.persist():
            self.profile_names.clear()
            self.profile_names.addItems(self.store.profiles)
            self.profile_names.setCurrentText(name)
            self.settings_message.setText(f"Saved {name}")
            refresh_names(self)

    def toggle_network(self):
        if self.preview_only:
            return
        if self.transport:
            self.disable_network()
            return
        self.stop("Live UDP enabled — return to Drive and arm")
        try:
            if self.read_fields() != self.profile:
                raise ValueError("Apply settings first")
            self.transport = UdpTransport(self.profile)
            self.transport.send(0, 0)
            self.last_send = time.monotonic()
            self.mode.setText("LIVE UDP • reception unverified")
            self.network_button.setText("Disable live UDP")
            self.arm_button.setText("Arm robot")
            self.settings_message.setText("Sending neutral. Return to Drive, center sticks, then arm.")
        except (ValueError, OSError) as exc:
            self.disable_network()
            self.settings_message.setText(str(exc))

    def disable_network(self):
        self.camera.stop_ptz()
        self.cancel_calibration("UDP disabled")
        self.connection.setText("UDP disabled • robot reception unknown")
        if self.transport:
            errors = self.transport.close()
            self.transport = None
            if errors:
                self.connection.setText("Neutral send failed • rely on onboard watchdog: " + errors[-1])
        self.drive.stop("UDP disabled — disarmed")
        self.mode.setText("PREVIEW • network off")
        if hasattr(self, "network_button"):
            self.network_button.setText("Enable live UDP (neutral only until armed)")
            self.arm_button.setText("Arm preview")

    def refresh_devices(self):
        self.stop("Controller refresh — select controller and re-arm")
        self.input.select(None)
        self.devices.blockSignals(True)
        self.devices.clear()
        self.devices.addItem("Select controller…", None)
        try:
            for index, name in self.input.devices():
                self.devices.addItem(f"{index}: {name}", index)
        except Exception as exc:
            self.raw.setText(str(exc))
        self.devices.blockSignals(False)
        self.input_ok = False

    def select_device(self, *_):
        self.stop("Controller selected — center sticks and re-arm")
        self.input_ok = False
        try:
            self.input.select(self.devices.currentData())
        except Exception as exc:
            self.raw.setText(str(exc))

    def arm(self):
        try:
            self.camera.poll()
            if self.camera.awaiting_video():
                self.stop("Wait for camera video, then center sticks and arm")
                return
            if self.read_fields() != self.profile:
                self.stop("Apply settings before arming")
                return
            # Read and validate fresh input at the actual arm click, not only the last tick.
            self.tick()
            if self.input_ok and self.tabs.currentIndex() == 0 and self.isActiveWindow():
                if not self.drive.arm(time.monotonic()):
                    self.drive.reason = "Hold both sticks centered for 0.5 seconds; release E-stop"
        except Exception as exc:
            self.stop(f"Cannot arm: {exc}")
        self.update_output()

    def stop(self, reason):
        self.camera.stop_ptz()
        self.cancel_calibration(reason)
        self.drive.stop(reason)
        if self.transport:
            errors = self.transport.neutral()
            if errors:
                self.drive.reason += " • neutral send failed"
        self.update_output()

    def cancel_calibration(self, reason):
        self.calibration.stop(reason)
        if hasattr(self, "cal_hold"):
            self.cal_hold.setDown(False)
            self.cal_test.setDown(False)
            self.calibration_controls()

    def application_state(self, state):
        if state != Qt.ApplicationState.ApplicationActive:
            self.stop("WINDOW INACTIVE — return and re-arm")

    def update_output(self):
        for side, meter, label, value in zip(("left", "right"), self.meters,
                                            self.command_labels, self.drive.output):
            shown, status = usable_output(self.profile, side, value)
            meter.setValue(round(abs(shown) * 100))
            direction = "forward" if value > 0 else "reverse"
            meter.setFormat(f"{shown * 100:+.1f}% • {direction} • {status}"
                            if value else "0% • STOPPED / neutral")
            label.setText(f"Actual command: {value * 100:+.2f}%" if value else "Actual command: 0.00% • neutral")
        if hasattr(self, "state"):
            self.state.setText(self.drive.reason)
        if hasattr(self, "arm_badge"):
            self.arm_badge.setText("CALIBRATING" if self.calibration.running else "ARMED" if self.drive.armed else "DISARMED")
        if hasattr(self, "cal_reading"):
            self.cal_cue.set_running(self.calibration.running)
            left, right = self.drive.output
            self.cal_reading.setText(f"Command: left {left * 100:+.0f}% / right {right * 100:+.0f}% "
                f"• ceiling {self.profile.speed * 100:.0f}% • "
                + ("TEST RUNNING" if self.calibration.running else "neutral / test stopped"))

    def tick(self):
        if self.closed:
            return
        now = time.monotonic()
        try:
            axes, stop_pressed, all_axes, buttons = self.input.read(self.profile)
            identity = getattr(self.input, "identity", lambda: None)()
            self.input_ok = True
            self.raw.setText("Raw axes: " + "  ".join(f"{i}: {v:+.2f}" for i, v in enumerate(all_axes))
                             + f"   •   Pressed buttons: {buttons}")
        except Exception as exc:
            axes, stop_pressed = (0.0, 0.0), False
            self.input_ok = False
            self.raw.setText(str(exc))
        if not self.input_ok:
            all_axes, buttons = [], []
            identity = None
        self.input_map.select(identity)
        self.input_map.update(buttons)
        self.deck_diagram.set_input(all_axes, buttons, self.input_map.mapping, self.profile)
        if self.input_dialog:
            self.input_dialog.render(all_axes, buttons)
        self.control_raw.setText(self.raw.text())
        try:
            if self.calibration.running:
                safe = (self.input_ok and self.isActiveWindow() and not stop_pressed
                    and self.tabs.currentIndex() == self.cal_page and self.transport is not None
                    and all(abs(v) <= self.profile.deadzone for v in axes))
                self.drive.output = self.calibration.tick(now, held=(self.cal_test if self.calibration.fixed_value is not None else self.cal_hold).isDown(), safe=safe)
                self.drive.reason = self.calibration.reason
                if not self.calibration.running:
                    self.cal_hold.setDown(False)
                    self.cal_test.setDown(False)
                    self.calibration_controls()
                    self.cal_message.setText(self.calibration.reason)
            else:
                self.drive.tick(now, axes, connected=self.input_ok,
                    active=self.isActiveWindow() and self.tabs.currentIndex() == 0,
                    stop_pressed=stop_pressed)
            if self.transport:
                self.transport.send(*self.drive.output)
                self.last_send = now
                self.connection.setText(f"UDP sent → {self.profile.host}:{self.profile.port} • robot reception UNKNOWN")
        except Exception as exc:
            self.stop(f"OUTPUT FAULT — {exc}")
            self.disable_network()
            self.drive.reason = f"OUTPUT FAULT — {exc}; live UDP disabled"
        # Camera faults never enter the motor OUTPUT FAULT path.
        try:
            self.camera.camera_input(getattr(self.input, "hats", []), buttons,
                self.input_map.mapping, self.profile.stop_button,
                self.input_ok and self.isActiveWindow() and self.tabs.currentIndex() == 0
                and not stop_pressed and not self.calibration.running
                and self.input_map.waiting is None)
        except Exception:
            self.camera.stop_ptz()
            self.camera.ptz_status.setPlainText("Camera input failed; release controls and reconnect the camera.")
        self.update_output()

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.stop("EXIT — neutral commanded")
        self.disable_network()
        self.input.close()
        self.camera.shutdown()

    def closeEvent(self, event):
        self.shutdown()
        event.accept()


def main():
    parser = argparse.ArgumentParser(description="DeckDrive tank-drive dashboard")
    parser.add_argument("--preview", action="store_true", help="Disable all live UDP for this session")
    parser.add_argument("--profiles", type=Path, help="Use a separate profile file")
    parser.add_argument("--smoke-test", action="store_true", help="Open preview, then automatically exit")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("DeckDrive")
    app.setStyleSheet(STYLE)
    # Block accidental duplicate senders from this app on the same user account.
    from PySide6.QtCore import QLockFile
    lock_dir = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(lock_dir / "controller.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.warning(None, "DeckDrive already running", "Close the other DeckDrive window first.")
        return 1
    window = Window(preview=args.preview or args.smoke_test, profile_path=args.profiles)
    app.aboutToQuit.connect(window.shutdown)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    window.show()
    if args.smoke_test:
        QTimer.singleShot(1000, app.quit)
    try:
        return app.exec()
    finally:
        window.shutdown()
        lock.unlock()
