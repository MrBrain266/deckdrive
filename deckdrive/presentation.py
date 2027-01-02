"""Presentation for the working legacy two-output controller."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton, QVBoxLayout,
    QHBoxLayout, QFormLayout, QScrollArea, QStackedWidget, QComboBox,
    QDoubleSpinBox, QSpinBox, QLineEdit, QCheckBox)
from .presets import PRESETS

STYLE = '''
QWidget { background: #0b141d; color: #e8f0f6; font-size: 15px; }
QLabel { background: transparent; }
QLabel#title { font-size: 28px; font-weight: bold; color: #f4f8fc; }
QLabel#section { font-size: 23px; font-weight: bold; }
QLabel#muted { color: #a4b8c8; }
QLabel#badge { color: #ffc46b; background: #292317; border: 1px solid #a97728; border-radius: 8px; padding: 7px 12px; font-weight: bold; }
QLabel#state { font-size: 16px; font-weight: bold; color: #bcd2df; padding: 4px; }
QFrame#card { background: #121f2b; border: 1px solid #344b5b; border-radius: 12px; }
QFrame#card QWidget { background: transparent; }
QPushButton { background: #203747; border: 1px solid #496575; border-radius: 9px; padding: 10px 15px; min-height: 23px; }
QFrame#card QPushButton { background: #203747; }
QPushButton:hover { background: #2a485a; border-color: #5bbdb7; }
QPushButton:checked, QPushButton#primary, QFrame#card QPushButton:checked, QFrame#card QPushButton#primary { background: #14534f; border: 1px solid #32dfca; }
QPushButton:disabled { color: #73818c; background: #14212b; border-color: #2a3b47; }
QPushButton#stop { background: #ad303e; border-color: #ef6471; font-size: 21px; font-weight: bold; }
QPushButton#arm { background: #17685f; border-color: #39bfae; font-size: 18px; }
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QFrame#card QComboBox, QFrame#card QLineEdit, QFrame#card QSpinBox, QFrame#card QDoubleSpinBox { background: #1b2d3b; border: 1px solid #415b6d; border-radius: 6px; padding: 7px; min-height: 22px; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #142430; border: 1px solid #344e60; border-radius: 8px; padding: 13px 28px; margin: 3px; font-size: 17px; font-weight: bold; }
QTabBar::tab:selected { background: #15554f; border-color: #32dfca; }
QFrame#camera { background: #080f17; border: 1px solid #2f4b60; border-radius: 12px; }
QProgressBar { background: #0c1822; border: 1px solid #38566a; border-radius: 6px; min-height: 28px; text-align: center; }
QProgressBar::chunk { background: #208e83; border-radius: 5px; }
QScrollArea { border: none; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 22px; height: 22px; border: 1px solid #7895a8; border-radius: 4px; background: #0c1822; }
QCheckBox::indicator:checked { background: #2ed6bc; border: 2px solid #c5fff3; }
'''


def label(text, kind='muted'):
    result = QLabel(text)
    result.setObjectName(kind)
    result.setWordWrap(True)
    return result


def card(title):
    frame = QFrame()
    frame.setObjectName('card')
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)
    layout.addWidget(label(title, 'section'))
    return frame, layout


def scroll_page(window, title):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(6, 10, 6, 6)
    layout.setSpacing(14)
    scroll.setWidget(page)
    index = window.tabs.addTab(scroll, title)
    return index, layout


class DeckDiagram(QWidget):
    """Illustrative layout; mappings are configured in the adjacent fields."""
    def __init__(self):
        super().__init__()
        self.axes = []
        self.buttons = []
        self.mapping = {}
        self.axis_indices = (1, 3)
        self.setMinimumSize(360, 190)
        self.setMaximumHeight(250)
        self.setAccessibleName('Steam Deck layout showing both sticks; use assignment fields alongside')

    def set_input(self, axes, buttons, mapping, profile):
        self.axes, self.buttons, self.mapping = axes, buttons, mapping
        self.axis_indices = (profile.left_axis, profile.right_axis)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(self.width() / 560, self.height() / 260)
        p.translate((self.width() - 560 * scale) / 2, (self.height() - 260 * scale) / 2)
        p.scale(scale, scale)
        p.setPen(QPen(QColor('#8ca5b7'), 2))
        p.setBrush(QColor('#142532'))
        p.drawRoundedRect(QRectF(12, 45, 536, 172), 48, 48)
        p.setBrush(QColor('#08121b'))
        p.drawRoundedRect(QRectF(177, 64, 206, 132), 8, 8)
        p.setPen(QColor('#a9c0cf'))
        p.setFont(QFont('Sans Serif', 12))
        p.drawText(QRectF(177, 64, 206, 132), Qt.AlignmentFlag.AlignCenter, 'LIVE INPUT\nMapped stick axes')
        for side, x in enumerate((130, 430)):
            p.setPen(QPen(QColor('#36dac4'), 3))
            p.setBrush(QColor('#174d48'))
            p.drawEllipse(QRectF(x-22, 73, 44, 44))
            index = self.axis_indices[side]
            value = self.axes[index] if index < len(self.axes) else 0
            p.setBrush(QColor('#75ffe2'))
            p.drawEllipse(QRectF(x-7, 88 + value*14, 14, 14))
            p.setPen(QPen(QColor('#7e9aaa'), 2))
            p.setBrush(QColor('#0b1924'))
            p.drawRoundedRect(QRectF(x-23, 134, 46, 46), 7, 7)
        p.setPen(QPen(QColor('#b3c6d2'), 8))
        p.drawLine(58, 85, 58, 119)
        p.drawLine(41, 102, 75, 102)
        p.setPen(QPen(QColor('#93aebd'), 1))
        p.setFont(QFont('Sans Serif', 8))
        for x,y,text in ((503,79,'Y'),(484,98,'X'),(522,98,'B'),(503,117,'A')):
            p.setBrush(QColor('#32dfca') if self.mapping.get(text) in self.buttons else QColor('#142532'))
            p.drawEllipse(QRectF(x-8,y-8,16,16))
            p.drawText(QRectF(x-8,y-8,16,16),Qt.AlignmentFlag.AlignCenter,text)
        p.setFont(QFont('Sans Serif', 10))
        p.drawText(QRectF(30,10,100,28),Qt.AlignmentFlag.AlignCenter,'L1 / L2')
        p.drawText(QRectF(430,10,100,28),Qt.AlignmentFlag.AlignCenter,'R1 / R2')
        p.end()


def build_settings(w):
    w.fields = {}
    def field(key, title, form, kind='float', lo=0, hi=1, step=.01):
        value = getattr(w.profile, key)
        if kind == 'text':
            widget = QLineEdit(value)
            widget.textEdited.connect(w.settings_edited)
        elif kind == 'bool':
            widget = QCheckBox(title)
            widget.setChecked(value)
            widget.toggled.connect(w.settings_edited)
        else:
            widget = QSpinBox() if kind == 'int' else QDoubleSpinBox()
            widget.setRange(lo, hi)
            widget.setSingleStep(int(step) if kind == 'int' else step)
            if kind != 'int': widget.setDecimals(2)
            widget.setValue(value)
            widget.valueChanged.connect(w.settings_edited)
        w.fields[key] = widget
        if kind == 'bool':
            form.addRow(widget)
        else:
            form.addRow(title, widget)
        return widget

    def apply_button(layout):
        button = QPushButton('Apply changes • disarms')
        button.setObjectName('primary')
        button.clicked.connect(w.apply_settings)
        layout.addWidget(button)

    w.robot_page, robot = scroll_page(w, 'Robot')
    row = QHBoxLayout()
    board, board_layout = card('Your robot')
    board_layout.addWidget(label('ESP32 • legacy two-output setup', 'section'))
    board_layout.addWidget(label('Motor + ESC\nWiring is defined by your existing firmware.'))
    w.motor_cards = []
    w.motor_editor = QStackedWidget()
    for i, side in enumerate(('left', 'right')):
        button = QPushButton()
        button.setCheckable(True)
        button.setMinimumHeight(66)
        def select_motor(checked=False, index=i):
            w.stop('Motor selected — disarmed')
            w.motor_editor.setCurrentIndex(index)
            for j, b in enumerate(w.motor_cards): b.setChecked(j == index)
        button.clicked.connect(select_motor)
        board_layout.addWidget(button)
        w.motor_cards.append(button)
        panel = QWidget()
        panel_box = QVBoxLayout(panel)
        panel_box.setContentsMargins(0, 0, 0, 0)
        panel_box.addWidget(label(f'Output {i+1} • motor settings', 'section'))
        panel_box.addWidget(label(f'Original sketch: GPIO {25+i} • not live board detection'))
        form = QFormLayout()
        form.setVerticalSpacing(12)
        field(side+'_label', 'Motor name', form, 'text')
        field('invert_'+side, 'Invert direction', form, 'bool')
        field(side+'_forward_min', 'Forward minimum', form)
        field(side+'_reverse_min', 'Reverse minimum', form)
        panel_box.addLayout(form)
        panel_box.addWidget(label('Minimums use 0–1: 0.32 means 32%. Use guided calibration to find them.'))
        calibration = QPushButton('Calibrate this motor')
        def open_calibration(checked=False, channel=i*2):
            w.tabs.setCurrentIndex(w.cal_page)
            w.cal_mode.setCurrentIndex(0)
            w.cal_channel.setCurrentIndex(channel)
        calibration.clicked.connect(open_calibration)
        panel_box.addWidget(calibration)
        controls = QPushButton('Configure controls')
        controls.clicked.connect(lambda: w.tabs.setCurrentIndex(w.controls_page))
        panel_box.addWidget(controls)
        panel_box.addStretch()
        w.motor_editor.addWidget(panel)
    wiring = QPushButton('Add motors / edit GPIO wiring…')
    wiring.clicked.connect(w.open_wiring)
    board_layout.addWidget(wiring)
    board_layout.addStretch()
    board_layout.addWidget(label('Two drive channels. The wiring builder can export extra ESC motors following either channel. Flashing is separate.'))
    inspector, inspector_layout = card('Selected device')
    inspector_layout.addWidget(w.motor_editor)
    apply_button(inspector_layout)
    row.addWidget(board, 1)
    row.addWidget(inspector, 2)
    robot.addLayout(row)
    w.motor_cards[0].setChecked(True)

    w.controls_page, controls = scroll_page(w, 'Controls')
    row = QHBoxLayout()
    overview, overview_box = card('Controller layout')
    w.deck_diagram = DeckDiagram()
    overview_box.addWidget(w.deck_diagram)
    map_button = QPushButton('Live input map / learn button labels')
    map_button.clicked.connect(w.open_input_map)
    overview_box.addWidget(map_button)
    overview_box.addWidget(label('Current build: two proportional motor axes and a controller E-stop.\n\nSticks show assigned axes; face buttons light after learning labels. Indices depend on Steam Input.'))
    choose = QPushButton('Select controller in Drive')
    choose.clicked.connect(lambda: w.tabs.setCurrentIndex(0))
    overview_box.addWidget(choose)
    w.control_raw = label('Select a controller in Drive to inspect input.')
    overview_box.addWidget(w.control_raw)
    overview_box.addStretch()
    mapping, mapping_box = card('Assignments & response')
    form = QFormLayout()
    form.setVerticalSpacing(12)
    field('left_axis', 'Output 1 axis', form, 'int', 0, 31, 1)
    field('right_axis', 'Output 2 axis', form, 'int', 0, 31, 1)
    field('stop_button', 'E-stop button index', form, 'int', 0, 63, 1)
    field('deadzone', 'Stick deadzone', form, lo=.02, hi=.4)
    field('speed', 'Maximum command', form, step=.05)
    field('ramp_seconds', 'Ramp time (seconds)', form, hi=3, step=.1)
    mapping_box.addLayout(form)
    mapping_box.addWidget(label('Stick up is negated by default. Test mappings in preview. Button-driven motors, trackpads and gyro are future additions.'))
    apply_button(mapping_box)
    row.addWidget(overview, 1)
    row.addWidget(mapping, 1)
    controls.addLayout(row)

    w.profiles_page, profiles = scroll_page(w, 'Setup')
    row = QHBoxLayout()
    saved, saved_box = card('Profiles & presets')
    w.profile_names = QComboBox()
    w.profile_names.addItems(w.store.profiles)
    w.profile_names.setCurrentText(w.store.selected)
    saved_box.addWidget(label('Saved profile'))
    saved_box.addWidget(w.profile_names)
    buttons = QHBoxLayout()
    for title, action in (('Load profile', w.load_profile), ('Save as…', w.save_profile)):
        button = QPushButton(title)
        button.clicked.connect(action)
        buttons.addWidget(button)
    saved_box.addLayout(buttons)
    saved_box.addWidget(label('Start a new robot profile'))
    w.preset_names = QComboBox()
    w.preset_names.addItems([p.name for p in PRESETS])
    saved_box.addWidget(w.preset_names)
    w.preset_description = label(PRESETS[0].description)
    w.preset_names.currentIndexChanged.connect(lambda i: w.preset_description.setText(PRESETS[i].description))
    saved_box.addWidget(w.preset_description)
    preset = QPushButton('Create new profile from preset')
    preset.clicked.connect(w.create_preset)
    saved_box.addWidget(preset)
    saved_box.addStretch()
    connection, connection_box = card('Robot connection')
    connection_box.addWidget(label('Join SteamDeck-Robot in Wi-Fi settings.'))
    form = QFormLayout()
    field('host', 'Robot IP address', form, 'text')
    field('port', 'UDP port', form, 'int', 1, 65535, 1)
    connection_box.addLayout(form)
    apply_button(connection_box)
    w.network_button = QPushButton('Enable live UDP (neutral until armed)')
    w.network_button.setEnabled(not w.preview_only)
    w.network_button.clicked.connect(w.toggle_network)
    connection_box.addWidget(w.network_button)
    connection_box.addWidget(label('Reception is unverified: the existing receiver sends no acknowledgement.\n\nThe onboard 300 ms watchdog remains in your ESP32 firmware.'))
    connection_box.addStretch()
    row.addWidget(saved, 1)
    row.addWidget(connection, 1)
    profiles.addLayout(row)
    camera, camera_box = card('Camera display • unverified on hardware')
    w.link_overlay = QCheckBox('Show ESP32 link quality on video')
    w.link_overlay.setChecked(w.profile.link_overlay)
    w.link_overlay.toggled.connect(w.camera_display_edited)
    camera_box.addWidget(w.link_overlay)
    w.camera_quality = QComboBox()
    w.camera_quality.addItem('Standard • 1280×720 • up to 15 updates/s', 'standard')
    w.camera_quality.addItem('Medium • 960×540 • 20 fps • unverified on hardware', 'medium')
    w.camera_quality.addItem('Higher • 1280×720 • up to 30 updates/s', 'higher')
    w.camera_quality.addItem('1080p 30 fps • unverified on hardware', '1080p')
    w.camera_quality.setCurrentIndex(w.camera_quality.findData(w.profile.camera_quality))
    w.camera_quality.currentIndexChanged.connect(w.camera_display_edited)
    camera_box.addWidget(w.camera_quality)
    camera_box.addWidget(label('Saved automatically in this profile. Quality applies on camera reconnect.\n'
                              'Standard uses stream2; other qualities use stream1. FPS shows displayed frames, not latency.\n'
                              'Higher is unchanged (1280×720 / 30 fps); stalls reported on Deck.\n'
                              'Ping needs an ICMP reply; Loss needs an ESP32 counter report.'))
    profiles.addWidget(camera)
    w.settings_message = label('Changes require Apply. Save as… keeps your profile for next time.')


def refresh_names(w):
    for i, side in enumerate(('left', 'right')):
        w.motor_cards[i].setText(f'{getattr(w.profile, side+"_label")}\nMotor + ESC  •  Output {i+1}')
    w.profile_badge.setText(w.store.selected)


class HoldCue(QWidget):
    """Non-interactive touch cue, refreshed by the existing UI tick."""
    def __init__(self):
        super().__init__()
        self.running = False
        self.setFixedSize(54, 54)
        self.setAccessibleName("Calibration stopped")

    def set_running(self, running):
        self.running = running
        self.setAccessibleName("Calibration active: release to stop" if running else "Calibration stopped")
        self.update()

    def paintEvent(self, event):
        import time
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor('#174d48' if self.running else '#1b2d3b'))
        p.setPen(QPen(QColor('#39e6c4' if self.running else '#9aafbd'), 2))
        p.drawEllipse(QRectF(15, 15, 24, 24))
        p.drawRoundedRect(QRectF(24, 22, 7, 25), 3, 3)
        if self.running:
            radius = 15 + (time.monotonic() % 1.0) * 10
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(27-radius, 27-radius, radius*2, radius*2))
        p.end()
