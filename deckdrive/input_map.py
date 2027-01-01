"""Observed input display; labels are learned rather than guessed from indices."""
import json
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton

BUTTON_NAMES = ('A','B','X','Y','L1','R1','L3','R3','L4','R4','L5','R5','Menu','View',
                'D-pad up','D-pad down','D-pad left','D-pad right')

class InputMap:
    def __init__(self, path):
        self.path = path
        self.device = None
        self.maps = {}
        self.mapping = {}
        self.waiting = None
        self.previous = set()
        self.message = 'Button labels need learning for this controller.'
        try:
            if path.exists():
                data=json.loads(path.read_text(encoding='utf-8'))
                if not isinstance(data,dict): raise ValueError('Invalid map')
                for k,v in data.items():
                    if not isinstance(k,str) or not isinstance(v,dict): raise ValueError('Invalid map')
                    if any(n not in BUTTON_NAMES or type(i) is not int or not 0<=i<128 for n,i in v.items()): raise ValueError('Invalid mapping')
                self.maps=data
        except (OSError, ValueError): self.message='Saved input map unreadable; learn again to replace it.'

    def select(self, identity):
        if identity != self.device:
            self.device=identity
            self.mapping=dict(self.maps.get(identity,{})) if identity else {}
            self.waiting=None
            self.previous=set()

    def learn(self, name):
        if not self.device:
            self.message='Select a controller in Drive first.'; return
        self.waiting=name
        self.message=f'Release held buttons, then press {name}. X/D-pad also identify camera controls; drive bindings stay unchanged.'

    def update(self, buttons):
        current=set(buttons)
        fresh=current-self.previous
        self.previous=current
        if self.waiting and len(fresh)==1:
            index=next(iter(fresh))
            self.mapping={k:v for k,v in self.mapping.items() if v!=index}
            self.mapping[self.waiting]=index
            self.maps[self.device]=dict(self.mapping)
            self.message=f'Learned {self.waiting}: button {index}. Drive assignments unchanged.'
            self.waiting=None
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                temp=self.path.with_suffix('.tmp')
                temp.write_text(json.dumps(self.maps,indent=2),encoding='utf-8');temp.replace(self.path)
            except OSError: self.message='Mapping active, but could not save it.'


class InputDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window=window
        self.setWindowTitle('Live controller input map')
        self.resize(800,450)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel('Live inputs • X/D-pad labels identify camera controls; motor assignments never change'))
        self.axes=QLabel();self.axes.setWordWrap(True);layout.addWidget(self.axes)
        self.buttons=QLabel();self.buttons.setWordWrap(True);layout.addWidget(self.buttons)
        self.named=QLabel();self.named.setWordWrap(True);layout.addWidget(self.named)
        row=QHBoxLayout()
        self.target=QComboBox();self.target.addItems(BUTTON_NAMES);row.addWidget(self.target)
        learn=QPushButton('Learn next button');learn.clicked.connect(self.learn);row.addWidget(learn)
        layout.addLayout(row)
        self.message=QLabel();self.message.setWordWrap(True);layout.addWidget(self.message)
        layout.addWidget(QLabel('A single D-pad hat is used directly. If exposed as buttons, learn all four D-pad labels.\nLearn X for local camera rest. E-stop conflicts disable camera input.\nAxis-based D-pads are unsupported; stick axes and safety inputs are never remapped.'))
        self.render([],[])

    def learn(self):
        self.window.stop('Learning controller label — disarmed')
        self.window.input_map.learn(self.target.currentText())
        self.message.setText(self.window.input_map.message)

    def render(self, axes, buttons):
        self.axes.setText('AXES\n'+'   '.join(f'{i}: {v:+.2f}' for i,v in enumerate(axes))
                          + '\nD-PAD HATS: ' + str(getattr(self.window.input, 'hats', [])))
        self.buttons.setText('PRESSED BUTTON INDICES\n'+(', '.join(map(str,buttons)) or 'None'))
        mapping=self.window.input_map.mapping
        self.named.setText('  '.join(f'<span style="color:{"#39e6c4" if mapping.get(n) in buttons else "#9aafbd"}">{n}: {"PRESSED" if mapping.get(n) in buttons else "—" if n in mapping else "unmapped"}</span>' for n in BUTTON_NAMES))
        self.message.setText(self.window.input_map.message)

    def closeEvent(self,event):
        self.window.input_map.waiting=None
        self.window.stop('Input map closed — disarmed')
        event.accept()
