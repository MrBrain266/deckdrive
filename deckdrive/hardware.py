"""Editable ESC wiring and sketch export; no implicit deployment to hardware."""
import json
from pathlib import Path

# Conservative classic ESP32 subset: excludes flash, input-only and strapping pins.
PINS = (4, 13, 14, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33)
DEFAULT_MOTORS = [dict(name='Left motor', pin=25, channel=0), dict(name='Right motor', pin=26, channel=1)]


def validate_motors(motors):
    if not isinstance(motors, list) or not 1 <= len(motors) <= 8:
        raise ValueError('Use 1–8 ESC motors')
    pins = set()
    for m in motors:
        if not isinstance(m, dict) or set(m) != {'name', 'pin', 'channel'}:
            raise ValueError('Invalid motor entry')
        if not isinstance(m['name'], str) or not m['name'].strip() or len(m['name']) > 28 or any(ord(c)<32 for c in m['name']):
            raise ValueError('Motor names must be 1–28 printable characters')
        if type(m['pin']) is not int or m['pin'] not in PINS or m['pin'] in pins:
            raise ValueError('Choose a supported, unused GPIO for every motor')
        if type(m['channel']) is not int or m['channel'] not in (0, 1):
            raise ValueError('Choose left or right drive channel')
        pins.add(m['pin'])
    return motors


def save_layout(path, motors):
    validate_motors(motors)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({'version':1, 'board':'classic-esp32', 'motors':motors}, indent=2), encoding='utf-8')
    temp.replace(path)


def load_layout(path):
    if not Path(path).exists(): return [dict(m) for m in DEFAULT_MOTORS]
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if data.get('version') != 1 or data.get('board') != 'classic-esp32':
        raise ValueError('Unsupported wiring file')
    return validate_motors(data['motors'])


def export_sketch(motors):
    validate_motors(motors)
    template = (Path(__file__).parent / 'assets' / 'esc_receiver.ino.template').read_text(encoding='utf-8-sig')
    # Only validated integers enter source. Names and credentials never become code.
    return template.replace('@PINS@', ', '.join(str(m['pin']) for m in motors)).replace(
        '@CHANNELS@', ', '.join(str(m['channel']) for m in motors)).replace('@COUNT@', str(len(motors)))
