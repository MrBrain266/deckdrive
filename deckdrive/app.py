import argparse
from pathlib import Path
import signal
import sys
import time

from PySide6.QtCore import Qt, QTimer, QStandardPaths
from PySide6.QtGui import QKeySequence, QShortcut, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QComboBox, QProgressBar, QTabWidget,
    QFormLayout, QDoubleSpinBox, QSpinBox, QCheckBox, QLineEdit, QInputDialog,
    QMessageBox, QScrollArea)
from .core import Drive, Profiles, Profile, Calibration, MINIMUM_FIELDS, encode_packet, usable_output
from .transport import UdpTransport
from .inputs import Joystick
from .camera import CameraPane
from .presets import PRESETS, make_preset

STYLE = """
QWidget { background: #101923; color: #e6eef5; font-size: 15px; }
QLabel#title { font-size: 26px; font-weight: bold; color: #66d9d0; }
QLabel#state { font-size: 19px; font-weight: bold; padding: 8px; }
QPushButton { background: #243c4d; border: 1px solid #486273; border-radius: 7px;
              padding: 10px 16px; min-height: 24px; }
QPushButton:hover { background: #33556b; }
QPushButton:disabled { color: #73818c; background: #1a2732; }
QPushButton#stop { background: #a62c39; font-size: 21px; font-weight: bold; }
QPushButton#arm { background: #17685f; font-size: 18px; }
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox { background: #213242; padding: 6px; }
QTabBar::tab { padding: 10px 24px; background: #213242; }
QTabBar::tab:selected { background: #38566a; }
QFrame#camera { background: #080f17; border: 1px solid #2f4b60; border-radius: 10px; }
QFrame#camera QLabel { background: transparent; }
QProgressBar { border: 1px solid #38566a; min-height: 26px; text-align: center; }
QProgressBar::chunk { background: #239b91; }
"""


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
        self.closed = False
        self.input_ok = False
        self.last_send = None
        self.setWindowTitle("DeckDrive • Robot control")
        logo_path = str(Path(__file__).parent / "assets" / "deckdrive-logo.png")
        self.setWindowIcon(QIcon(logo_path))
        self.resize(1180, 740)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(logo_path).scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        title = QLabel("DeckDrive")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        self.mode = QLabel("PREVIEW • network off")
        header.addWidget(self.mode)
        layout.addLayout(header)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        dashboard = QWidget()
        dash = QVBoxLayout(dashboard)
        self.tabs.addTab(dashboard, "Drive")
        self.camera = CameraPane()
        dash.addWidget(self.camera, 1)
        self.connection = QLabel("Robot reception: unknown • legacy UDP has no acknowledgement")
        self.connection.setWordWrap(True)
        dash.addWidget(self.connection)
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
        dash.addLayout(row)
        self.raw = QLabel("Controller: none selected")
        self.raw.setWordWrap(True)
        self.diagnostics = QCheckBox("Show controller diagnostics")
        self.diagnostics.toggled.connect(self.raw.setVisible)
        dash.addWidget(self.diagnostics)
        self.raw.hide()
        dash.addWidget(self.raw)
        controls = QHBoxLayout()
        self.devices = QComboBox()
        controls.addWidget(self.devices, 1)
        refresh = QPushButton("Refresh controllers")
        refresh.clicked.connect(self.refresh_devices)
        controls.addWidget(refresh)
        dash.addLayout(controls)
        self.devices.currentIndexChanged.connect(self.select_device)
        self.make_settings()
        self.make_calibration()
        self.state = QLabel(self.drive.reason)
        self.state.setObjectName("state")
        self.state.setWordWrap(True)
        layout.addWidget(self.state)
        actions = QHBoxLayout()
        self.arm_button = QPushButton("Arm preview")
        self.arm_button.setObjectName("arm")
        self.arm_button.clicked.connect(self.arm)
        actions.addWidget(self.arm_button)
        self.stop_button = QPushButton("E-STOP  •  Esc / Space")
        self.stop_button.setObjectName("stop")
        self.stop_button.clicked.connect(lambda: self.stop("E-STOP — center sticks, then re-arm"))
        actions.addWidget(self.stop_button, 2)
        layout.addLayout(actions)
        self.shortcuts = []
        for key in ("Escape", "Space"):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda: self.stop("E-STOP — center sticks, then re-arm"))
            self.shortcuts.append(shortcut)
        self.tabs.currentChanged.connect(lambda _: self.stop("Page changed — disarmed"))
        QApplication.instance().applicationStateChanged.connect(self.application_state)
        self.update_motor_names()
        self.refresh_devices()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)  # Preserve the working sender's 20 Hz cadence.
        if self.store.warning:
            QTimer.singleShot(0, lambda: QMessageBox.warning(self, "Profile file", self.store.warning))

    def make_settings(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        form = QFormLayout(page)
        self.profile_names = QComboBox()
        self.profile_names.addItems(self.store.profiles)
        self.profile_names.setCurrentText(self.store.selected)
        form.addRow("Saved profile", self.profile_names)
        buttons = QHBoxLayout()
        load = QPushButton("Load profile")
        load.clicked.connect(self.load_profile)
        save = QPushButton("Save as…")
        save.clicked.connect(self.save_profile)
        buttons.addWidget(load)
        buttons.addWidget(save)
        form.addRow(buttons)
        self.preset_names = QComboBox()
        self.preset_names.addItems([p.name for p in PRESETS])
        form.addRow("Starter preset", self.preset_names)
        self.preset_description = QLabel(PRESETS[0].description)
        self.preset_description.setWordWrap(True)
        self.preset_names.currentIndexChanged.connect(lambda i: self.preset_description.setText(PRESETS[i].description))
        form.addRow(self.preset_description)
        preset_button = QPushButton("Create new profile from preset")
        preset_button.clicked.connect(self.create_preset)
        form.addRow(preset_button)
        self.fields = {}
        specs = [("speed", "Maximum command", 0, 1, 0.05),
                 ("deadzone", "Stick deadzone", 0.02, 0.4, 0.01),
                 ("ramp_seconds", "Ramp time, neutral to maximum (seconds)", 0, 3, 0.1)]
        specs += [(name, name.replace("_", " ").title() + " (0–1)", 0, 1, .01) for name in MINIMUM_FIELDS]
        for key, label, lo, hi, step in specs:
            widget = QDoubleSpinBox()
            widget.setRange(lo, hi)
            widget.setSingleStep(step)
            widget.setDecimals(2)
            widget.setValue(getattr(self.profile, key))
            widget.valueChanged.connect(self.settings_edited)
            self.fields[key] = widget
            form.addRow(label, widget)
        for key, label, hi in (("left_axis", "Left Y axis index", 31),
                               ("right_axis", "Right Y axis index", 31),
                               ("stop_button", "Controller E-stop button index", 63),
                               ("port", "Robot UDP port", 65535)):
            widget = QSpinBox()
            widget.setRange(1 if key == "port" else 0, hi)
            widget.setValue(getattr(self.profile, key))
            widget.valueChanged.connect(self.settings_edited)
            self.fields[key] = widget
            form.addRow(label, widget)
        for key, label in (("invert_left", "Invert left motor"), ("invert_right", "Invert right motor")):
            widget = QCheckBox(label)
            widget.setChecked(getattr(self.profile, key))
            widget.toggled.connect(self.settings_edited)
            self.fields[key] = widget
            form.addRow(widget)
        for key, label in (("left_label", "Output 1 role / name"), ("right_label", "Output 2 role / name"),
                           ("host", "Robot IPv4 address")):
            widget = QLineEdit(getattr(self.profile, key))
            widget.textEdited.connect(self.settings_edited)
            self.fields[key] = widget
            form.addRow(label, widget)
        note = QLabel("Existing protocol: left,right • two decimal places • 20 Hz • no firmware change.\n"
                      "Values are signed −1 to +1; neutral is 0.00,0.00.\n"
                      "Stick up is negated by default. Axis/button indices vary with Steam Input.\n"
                      "Use preview to check all axes and the controller E-stop before live operation.")
        note.setWordWrap(True)
        form.addRow(note)
        apply = QPushButton("Apply settings (disarms)")
        apply.clicked.connect(self.apply_settings)
        form.addRow(apply)
        self.network_button = QPushButton("Enable live UDP (neutral only until armed)")
        self.network_button.setEnabled(not self.preview_only)
        self.network_button.clicked.connect(self.toggle_network)
        form.addRow(self.network_button)
        self.settings_message = QLabel("Settings changes require Apply. The onboard 300 ms watchdog remains in your ESP32 firmware.")
        self.settings_message.setWordWrap(True)
        form.addRow(self.settings_message)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Settings / profiles")

    def make_calibration(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        box = QVBoxLayout(page)
        note = QLabel("Find the starting command • review • hold to test • accept\n"
            "Keep wheels clear and the battery disconnect accessible. Select a controller in Drive, "
            "enable UDP in Settings, then keep both sticks centered. Watch for movement; there is no motion sensor.")
        note.setWordWrap(True)
        box.addWidget(note)
        self.cal_mode = QComboBox()
        self.cal_mode.addItems(["Manual • one motor / direction", "Full calibration • all four directions"])
        box.addWidget(self.cal_mode)
        self.cal_step = QLabel()
        box.addWidget(self.cal_step)
        self.cal_channel = QComboBox()
        self.cal_channel.addItems(["Left • forward (+)", "Left • reverse (−)",
                                   "Right • forward (+)", "Right • reverse (−)"])
        box.addWidget(self.cal_channel)
        self.cal_hold = HoldButton("HOLD TO FIND START • release when motor spins")
        self.cal_hold.setAutoRepeat(False)
        self.cal_hold.pressed.connect(self.start_calibration)
        self.cal_hold.released.connect(self.release_calibration)
        box.addWidget(self.cal_hold)
        self.cal_reading = QLabel("Output: 0% • test not running")
        self.cal_reading.setWordWrap(True)
        box.addWidget(self.cal_reading)
        row = QHBoxLayout()
        row.addWidget(QLabel("Review command (0.32 = 32%)"))
        self.cal_minus = QPushButton("− 0.01")
        self.cal_value = QDoubleSpinBox()
        self.cal_value.setDecimals(2)
        self.cal_value.setRange(0, self.profile.speed)
        self.cal_value.setSingleStep(.01)
        self.cal_plus = QPushButton("+ 0.01")
        self.cal_minus.clicked.connect(lambda: self.cal_value.setValue(self.cal_value.value() - .01))
        self.cal_plus.clicked.connect(lambda: self.cal_value.setValue(self.cal_value.value() + .01))
        row.addWidget(self.cal_minus)
        row.addWidget(self.cal_value)
        row.addWidget(self.cal_plus)
        box.addLayout(row)
        self.cal_test = HoldButton("HOLD TO TEST REVIEW VALUE • release to stop (5s max)")
        self.cal_test.setAutoRepeat(False)
        self.cal_test.pressed.connect(lambda: self.start_calibration(fixed=True))
        self.cal_test.released.connect(self.release_calibration)
        box.addWidget(self.cal_test)
        self.cal_record = QPushButton("Accept value for this direction")
        self.cal_record.clicked.connect(self.record_calibration)
        box.addWidget(self.cal_record)
        self.cal_values = QLabel()
        self.cal_values.setWordWrap(True)
        box.addWidget(self.cal_values)
        self.cal_save = QPushButton("Apply and save thresholds to selected profile")
        self.cal_save.clicked.connect(self.save_calibration)
        box.addWidget(self.cal_save)
        self.cal_message = QLabel("Find a starting value or enter one manually, then hold to test it.")
        self.cal_message.setWordWrap(True)
        box.addWidget(self.cal_message)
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
        self.cal_mode.setEnabled(not running)
        self.cal_channel.setEnabled(not running and not full)
        for widget in (self.cal_value, self.cal_minus, self.cal_plus):
            widget.setEnabled(not running)
        self.cal_hold.setEnabled(not running or self.calibration.fixed_value is None)
        self.cal_test.setEnabled((not running and self.cal_value.value() > 0) or
                                 (running and self.calibration.fixed_value is not None))
        self.cal_record.setEnabled(not running and self.calibration.candidate is not None)
        self.cal_record.setText("Accept & next direction" if full and channel < 3 else
                                "Accept final direction" if full else "Accept value for this direction")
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
        self.cal_message.setText("Find a starting value or adjust the saved value, then hold to test. Positive / negative are packet directions.")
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
            self.cal_values.setText("Pending minimums: " + " | ".join(
                f"{name.replace('_min', '').replace('_', ' ')} {self.fields[name].value() * 100:.0f}%"
                for name in MINIMUM_FIELDS))

    def start_calibration(self, *, fixed=False):
        self.stop("Calibration — normal drive disarmed")
        try:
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
                self.cal_message.setText(f"Saved to {self.store.selected}. Enable UDP and re-arm in Drive to test.")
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
        data = {}
        for key, widget in self.fields.items():
            if isinstance(widget, QCheckBox):
                data[key] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                data[key] = widget.text()
            else:
                data[key] = widget.value()
        return Profile(**data).validate()

    def apply_settings(self):
        self.disable_network()
        self.stop("Settings applied — center sticks and re-arm")
        try:
            self.profile = self.read_fields()
            self.drive = Drive(self.profile)
            self.update_motor_names()
            self.cal_value.blockSignals(True)
            self.cal_value.setMaximum(self.profile.speed)
            self.cal_value.blockSignals(False)
            sample = encode_packet(0.25, -0.5)
            self.settings_message.setText(f"Applied. Example bytes: {sample!r}. Save as to persist.")
            return True
        except (ValueError, UnicodeError) as exc:
            self.settings_message.setText(str(exc))
            return False

    def load_profile(self):
        self.disable_network()
        self.stop("Profile changed — disarmed")
        self.store.selected = self.profile_names.currentText()
        self.profile = self.store.profiles[self.store.selected]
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
        if hasattr(self, "cal_reading"):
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
            self.input_ok = True
            self.raw.setText("Raw axes: " + "  ".join(f"{i}: {v:+.2f}" for i, v in enumerate(all_axes))
                             + f"   •   Pressed buttons: {buttons}")
        except Exception as exc:
            axes, stop_pressed = (0.0, 0.0), False
            self.input_ok = False
            self.raw.setText(str(exc))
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
        self.update_output()

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.stop("EXIT — neutral commanded")
        self.disable_network()
        self.input.close()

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
