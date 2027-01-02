"""Pure control logic. No GUI, network, or hardware dependencies."""
from dataclasses import dataclass, asdict
import math
import ipaddress
import json
import os
from pathlib import Path
import tempfile


@dataclass(frozen=True)
class Profile:
    host: str = "192.168.4.1"
    port: int = 4210
    speed: float = 0.35
    deadzone: float = 0.15
    invert_left: bool = False
    invert_right: bool = False
    ramp_seconds: float = 0.5
    left_axis: int = 1
    right_axis: int = 3
    stop_button: int = 1
    left_label: str = "Left drive"
    right_label: str = "Right drive"
    left_forward_min: float = 0.0
    left_reverse_min: float = 0.0
    right_forward_min: float = 0.0
    right_reverse_min: float = 0.0
    link_overlay: bool = True
    camera_quality: str = "standard"

    def validate(self):
        if type(self.link_overlay) is not bool or self.camera_quality not in ("standard", "medium", "higher", "1080p"):
            raise ValueError("Invalid camera display settings")
        for label in (self.left_label, self.right_label):
            if not isinstance(label, str) or not label.strip() or len(label) > 28 or any(ord(c) < 32 for c in label):
                raise ValueError("Motor labels must be 1–28 printable characters")
        ip = ipaddress.IPv4Address(self.host)
        if ip.is_multicast or ip.is_unspecified or int(ip) == 0xffffffff:
            raise ValueError("Use a unicast robot IPv4 address")
        for name, lo, hi in (("port", 1, 65535), ("left_axis", 0, 31),
                             ("right_axis", 0, 31), ("stop_button", 0, 63)):
            value = getattr(self, name)
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError(f"Invalid {name}")
        if self.left_axis == self.right_axis:
            raise ValueError("Left and right must use different axes")
        for name, lo, hi in (("speed", 0, 1), ("deadzone", 0.02, 0.4),
                             ("ramp_seconds", 0, 3)):
            value = getattr(self, name)
            if type(value) not in (float, int) or not math.isfinite(value) or not lo <= value <= hi:
                raise ValueError(f"Invalid {name}")
        if type(self.invert_left) is not bool or type(self.invert_right) is not bool:
            raise ValueError("Inversion must be true or false")
        for name in MINIMUM_FIELDS:
            value = getattr(self, name)
            if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= self.speed:
                raise ValueError(f"{name} must be between zero and Maximum command")
        return self


MINIMUM_FIELDS = ("left_forward_min", "left_reverse_min", "right_forward_min", "right_reverse_min")


def encode_packet(left, right):
    if not all(math.isfinite(v) and -1 <= v <= 1 for v in (left, right)):
        raise ValueError("Invalid motor command")
    # Exactly the user's working tankdrive.py format: no newline or prefix.
    return f"{left:.2f},{right:.2f}".encode("ascii")


def usable_output(profile, side, command):
    """Display-only fraction above the selected direction's starting minimum."""
    if command == 0:
        return 0.0, "stopped"
    minimum = getattr(profile, f"{side}_{'forward' if command > 0 else 'reverse'}_min")
    span = profile.speed - minimum
    if span <= 0:
        return 0.0, "fixed output — no range"
    if abs(command) < minimum:
        return 0.0, "below minimum"
    fraction = min(1.0, max(0.0, (abs(command) - minimum) / span))
    return math.copysign(fraction, command), "at minimum" if fraction == 0 else "usable drive"


class Drive:
    """Latched stops. Arming always requires fresh, centered input."""
    def __init__(self, profile):
        self.profile = profile.validate()
        self.armed = False
        self.reason = "DISARMED — center sticks, then arm"
        self.output = (0.0, 0.0)
        self.center_since = None
        self.last_tick = None

    def stop(self, reason):
        self.armed = False
        self.reason = reason
        self.output = (0.0, 0.0)
        self.center_since = None
        return self.output

    def arm(self, now):
        if (self.center_since is None or now - self.center_since < 0.5
                or self.last_tick is None or not 0 <= now - self.last_tick < 0.1):
            return False
        self.armed = True
        self.reason = "ARMED"
        return True

    def tick(self, now, axes, *, connected=True, active=True, stop_pressed=False):
        dt = 0.02 if self.last_tick is None else now - self.last_tick
        self.last_tick = now
        if stop_pressed:
            return self.stop("E-STOP — release button, center sticks, then arm")
        if not connected:
            return self.stop("CONTROLLER LOST — reconnect and re-arm")
        if not active:
            return self.stop("WINDOW INACTIVE — return and re-arm")
        if dt < 0 or dt >= 0.2:
            return self.stop("CONTROL LOOP DELAY — center sticks and re-arm")
        if len(axes) != 2 or not all(math.isfinite(v) and abs(v) <= 1.01 for v in axes):
            return self.stop("INVALID INPUT")
        p = self.profile
        if all(abs(v) <= p.deadzone for v in axes):
            if self.center_since is None:
                self.center_since = now
        else:
            self.center_since = None
        if not self.armed:
            return (0.0, 0.0)
        result = []
        for side, raw, invert, previous in zip(("left", "right"), axes, (p.invert_left, p.invert_right), self.output):
            # pygame stick-up is normally negative. Motor inversion is additional.
            raw = max(-1.0, min(1.0, -raw)) * (-1 if invert else 1)
            minimum = getattr(p, f"{side}_{'forward' if raw > 0 else 'reverse'}_min")
            target = 0.0 if abs(raw) <= p.deadzone else math.copysign(
                minimum + (abs(raw) - p.deadzone) / (1 - p.deadzone) * (p.speed - minimum), raw)
            # Neutral bypasses smoothing; reversal passes through neutral for one tick.
            if target == 0 or target * previous < 0:
                result.append(0.0)
            elif p.ramp_seconds == 0:
                result.append(target)
            else:
                delta = min(dt, 0.05) * p.speed / p.ramp_seconds
                # Deliberately cross the calibrated starting band on leaving neutral.
                if previous == 0 and minimum:
                    previous = math.copysign(minimum, target)
                result.append(previous + max(-delta, min(delta, target - previous)))
        self.output = tuple(result)
        return self.output


class Calibration:
    """One output at a time, unshaped commands, hold-to-run and latched faults."""
    def __init__(self):
        self.running = False
        self.output = (0.0, 0.0)
        self.candidate = None
        self.last_tick = None
        self.started = None
        self.level = 0.0
        self.fixed_value = None
        self.reason = "Select a motor and direction, then hold the test button"

    def start(self, now, channel, ceiling, *, fixed_value=None):
        if channel not in range(4) or not math.isfinite(ceiling) or not 0 < ceiling <= 1:
            raise ValueError("Invalid calibration channel or ceiling")
        if fixed_value is not None and (not math.isfinite(fixed_value) or not 0 < fixed_value <= ceiling):
            raise ValueError("Test value must be above zero and at or below the ceiling")
        self.channel = channel
        self.ceiling = ceiling
        self.fixed_value = fixed_value
        self.running = True
        self.output = (0.0, 0.0)
        self.candidate = None
        self.level = 0.0
        self.last_tick = self.started = now
        self.reason = ("Testing selected value — release to stop" if fixed_value is not None else
                       "Finding start — release as soon as the motor begins spinning")

    def stop(self, reason, *, capture=False):
        self.candidate = (self.channel, abs(self.output[self.channel // 2])) if (
            capture and self.running and any(self.output)) else None
        self.running = False
        self.output = (0.0, 0.0)
        self.reason = reason
        return self.output

    def tick(self, now, *, held, safe):
        if not self.running:
            return (0.0, 0.0)
        dt = now - self.last_tick
        self.last_tick = now
        if not safe or not 0 <= dt < 0.2:
            return self.stop("Test interrupted — neutral; release and start again")
        if not held:
            return self.stop("Released — neutral", capture=True)
        limit = 5 if self.fixed_value is not None else 20
        if now - self.started >= limit:
            return self.stop(f"{limit}-second test limit — neutral")
        self.level = self.fixed_value if self.fixed_value is not None else min(
            self.ceiling, self.level + min(dt, .05) * .05)
        # Record exactly what the two-decimal legacy packet can transmit.
        value = min(math.floor(self.ceiling * 100 + 1e-8) / 100, float(f"{self.level:.2f}"))
        result = [0.0, 0.0]
        result[self.channel // 2] = value * (1 if self.channel % 2 == 0 else -1)
        self.output = tuple(result)
        return self.output


def config_path():
    base = Path(os.environ.get("APPDATA", str(Path.home()))) if os.name == "nt" else Path(
        os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return base / "DeckDrive" / "profiles.json"


class Profiles:
    def __init__(self, path=None):
        self.path = Path(path) if path else config_path()
        self.profiles = {"Steam Deck robot": Profile()}
        self.selected = "Steam Deck robot"
        self.warning = ""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if data["version"] != 1 or not data["profiles"]:
                    raise ValueError("Unknown or empty profile file")
                profiles = {name: Profile(**value).validate() for name, value in data["profiles"].items()}
                if not all(isinstance(n, str) and 0 < len(n) <= 80 for n in profiles):
                    raise ValueError("Invalid profile names")
                if data["selected"] not in profiles:
                    raise ValueError("Selected profile missing")
                self.profiles, self.selected = profiles, data["selected"]
            except (ValueError, TypeError, KeyError, OSError) as exc:
                self.warning = f"Could not load profiles: {exc}. Defaults loaded; original file retained."

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": 1, "selected": self.selected,
                "profiles": {n: asdict(p.validate()) for n, p in self.profiles.items()}}
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
