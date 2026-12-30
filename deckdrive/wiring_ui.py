"""Wiring editor. Exporting does not flash or alter the connected robot."""
from pathlib import Path
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QLineEdit, QComboBox, QFileDialog, QHeaderView)
from .hardware import PINS, load_layout, save_layout, export_sketch, validate_motors

class WiringDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('Motor wiring • classic ESP32')
        self.resize(920, 580)
        self.path = window.store.path.with_name('hardware-layout.json')
        layout = QVBoxLayout(self)
        note = QLabel('Motor + ESC wiring project • classic ESP32 DevKit\n'
            'Add/remove physical motors and choose GPIOs. Each motor follows LEFT or RIGHT drive.\n'
            'Saving edits does not change the board: export and flash the matching sketch yourself.\n'
            'Verify your exact board pinout. GPIOs are ESC signal connections, not motor power.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(['Motor name', 'GPIO signal pin', 'Drive channel'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        self.message = QLabel('Draft wiring is separate from saved drive profiles. Servo-position outputs are not supported yet.')
        self.message.setWordWrap(True)
        buttons = QHBoxLayout()
        for title, action in [('Add ESC motor', self.add_motor), ('Remove selected motor', self.remove_motor),
                              ('Save wiring project', self.save), ('Export Arduino sketch…', self.export)]:
            b = QPushButton(title); b.clicked.connect(action); buttons.addWidget(b)
        layout.addLayout(buttons)
        layout.addWidget(self.message)
        try:
            for m in load_layout(self.path): self.add_motor(m)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.message.setText(f'Could not load wiring; file unchanged: {exc}')

    def add_motor(self, motor=None):
        if self.table.rowCount() >= 8:
            self.message.setText('This initial ESC builder supports up to eight motors.'); return
        if not isinstance(motor, dict):
            used = {self.table.cellWidget(i, 1).currentData() for i in range(self.table.rowCount())}
            motor = dict(name=f'Motor {self.table.rowCount()+1}', pin=next(p for p in PINS if p not in used), channel=0)
        row = self.table.rowCount(); self.table.insertRow(row)
        name = QLineEdit(motor['name']); name.setMaxLength(28)
        pin = QComboBox()
        for value in PINS: pin.addItem(f'GPIO {value}', value)
        pin.setCurrentIndex(pin.findData(motor['pin']))
        channel = QComboBox(); channel.addItems(['Left drive', 'Right drive']); channel.setCurrentIndex(motor['channel'])
        for col, widget in enumerate((name,pin,channel)): self.table.setCellWidget(row,col,widget)
        self.table.setRowHeight(row, 50)
        self.table.selectRow(row)

    def remove_motor(self):
        row = self.table.currentRow()
        if row >= 0: self.table.removeRow(row)

    def motors(self):
        return validate_motors([dict(name=self.table.cellWidget(i,0).text().strip(),
            pin=self.table.cellWidget(i,1).currentData(), channel=self.table.cellWidget(i,2).currentIndex())
            for i in range(self.table.rowCount())])

    def save(self):
        try:
            save_layout(self.path, self.motors())
            self.message.setText('Wiring project saved locally. Board unchanged; export and flash to deploy.')
        except (ValueError, OSError) as exc: self.message.setText(str(exc))

    def export(self):
        try: sketch = export_sketch(self.motors())
        except ValueError as exc: self.message.setText(str(exc)); return
        folder = QFileDialog.getExistingDirectory(self, 'Choose a folder for the new Arduino sketch')
        if not folder: return
        try:
            import time
            destination = Path(folder) / f'DeckDriveReceiver_{time.time_ns()}'
            destination.mkdir()
            path = destination / (destination.name + '.ino')
            path.write_text(sketch, encoding='utf-8')
            self.message.setText('Exported to ' + str(path) + '\nSet your Wi-Fi password locally, compile and flash with motor power disconnected. Not hardware verified.')
        except OSError as exc: self.message.setText(str(exc))
