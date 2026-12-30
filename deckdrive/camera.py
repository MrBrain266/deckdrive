"""Camera UI boundary. Future backends must decode off the control/UI thread."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class CameraPane(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("camera")
        layout = QVBoxLayout(self)
        title = QLabel("CAMERA BAY")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        message = QLabel("Live video comes next\n\nNo camera connected")
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(message)
        layout.addStretch()
