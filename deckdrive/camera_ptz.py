"""Camera-only input and bounded ONVIF work. No drive or UDP dependencies."""
from datetime import timedelta
import hashlib
import html
import base64
import logging
import math
import re
from queue import Queue, Empty, Full
import threading
import time
from urllib.parse import quote, quote_plus

DIRECTIONS = ("D-pad up", "D-pad down", "D-pad left", "D-pad right")


def safe_error(error, config):
    text = str(error)
    text = re.sub(r"(?is)<(?:\w+:)?Security\b.*?</(?:\w+:)?Security>", "[authentication removed]", text)
    text = re.sub(r"(?i)(https?|rtsp)://[^\s/]*@", r"\1://[account removed]@", text)
    text = re.sub(r"(?im)(?:proxy-)?authorization\s*:[^\r\n]*", "[authentication removed]", text)
    basic = base64.b64encode(f"{config.username}:{config.password}".encode()).decode()
    text = text.replace(basic, "[redacted]")
    for value in sorted((config.username, config.password), key=len, reverse=True):
        if value:
            variants = {value, quote(value, safe=""), quote_plus(value), html.escape(value),
                        base64.b64encode(value.encode()).decode()}
            variants.add(quote(quote(value, safe=""), safe=""))
            for encoded in sorted(variants, key=len, reverse=True):
                text = text.replace(encoded, "[redacted]")
    return text if len(text) <= 2000 else text[:2000] + " [truncated]"


def camera_inputs(hats, buttons, mapping, stop_button):
    """Only hats/buttons are accepted; axes and safety bindings cannot be remapped."""
    if hats is None:
        raise ValueError("D-pad input read failed; camera controls stopped.")
    names = [name for name in (*DIRECTIONS, "X") if name in mapping]
    indices = [mapping[name] for name in names]
    if stop_button in indices or len(indices) != len(set(indices)):
        raise ValueError("Camera mapping conflicts with E-stop or another camera action. Relearn camera labels.")
    pressed = set(buttons)
    if hats:
        if len(hats) != 1:
            raise ValueError("Multiple D-pad hats exposed; select a controller layout with one hat.")
        direction = tuple(hats[0])
        if len(direction) != 2 or any(v not in (-1, 0, 1) for v in direction):
            raise ValueError("Invalid D-pad hat input.")
    elif all(name in mapping for name in DIRECTIONS):
        up, down, left, right = (mapping[name] in pressed for name in DIRECTIONS)
        direction = (int(right) - int(left), int(up) - int(down))
    else:
        direction = (0, 0)
    return direction, mapping.get("X") in pressed


class OnvifCamera:
    def __init__(self, config):
        # SOAP debug output can contain authentication. Never route it to diagnostics.
        for name in ("onvif", "zeep", "urllib3", "requests"):
            logger = logging.getLogger(name)
            logger.handlers = [logging.NullHandler()]
            logger.propagate = False
        from onvif import ONVIFClient
        from onvif.operator import CacheMode
        self.client = ONVIFClient(config.host, 2020, config.username, config.password,
                                  timeout=1, cache=CacheMode.MEM, capture_xml=False)
        self.ptz = self.client.ptz()
        media = self.client.media()
        for service in (self.client.devicemgmt(), media, self.ptz):
            transport = service.operator.client.transport
            transport.load_timeout = transport.operation_timeout = 1
            transport.session.max_redirects = 0
            for adapter in transport.session.adapters.values():
                from urllib3.util.retry import Retry
                adapter.max_retries = Retry(total=0, connect=0, read=0, redirect=0, status=0)
        info = self.client.devicemgmt().GetDeviceInformation()
        self.is_c207 = "C207" in str(info.Model).upper()
        self.identity = hashlib.sha256(f"{info.Manufacturer}|{info.Model}|{info.SerialNumber}".encode()).hexdigest()
        profiles = media.GetProfiles()
        profile = next((p for p in profiles if getattr(p, "PTZConfiguration", None)), None)
        if profile is None:
            raise ValueError("Camera reports no PTZ media profile.")
        self.token = profile.token
        self.node_token = profile.PTZConfiguration.NodeToken
        self.default_space = getattr(profile.PTZConfiguration, "DefaultAbsolutePantTiltPositionSpace", None)
        options = self.ptz.GetConfigurationOptions(ConfigurationToken=profile.PTZConfiguration.token)
        self.spaces = options.Spaces
        self.can_report_position = bool(getattr(self.spaces, "AbsolutePanTiltPositionSpace", None))
        self.timeout_range = options.PTZTimeout

    def position(self):
        status = self.ptz.GetStatus(ProfileToken=self.token)
        position = getattr(getattr(status, "Position", None), "PanTilt", None)
        if position is None:
            raise ValueError("Camera did not report pan/tilt position; local rest is unavailable.")
        return {"x": float(position.x), "y": float(position.y),
                "space": position.space or self.default_space}

    def validate_position(self, position):
        spaces = getattr(self.spaces, "AbsolutePanTiltPositionSpace", None) or []
        space = next((s for s in spaces if s.URI == position.get("space")), None)
        if space is None:
            raise ValueError("Camera does not support this absolute pan/tilt position space.")
        for key, limits in (("x", space.XRange), ("y", space.YRange)):
            value = position.get(key)
            if type(value) not in (float, int) or not math.isfinite(value) or not limits.Min <= value <= limits.Max:
                raise ValueError("Rest position is outside the camera's reported limits.")

    def move(self, direction):
        spaces = getattr(self.spaces, "ContinuousPanTiltVelocitySpace", None) or []
        if not spaces:
            raise ValueError("Camera reports no continuous pan/tilt support.")
        space = spaces[0]
        if not self.timeout_range or not self.timeout_range.Min <= timedelta(seconds=1) <= self.timeout_range.Max:
            raise ValueError("Camera does not advertise a one-second movement timeout.")
        velocity = {"space": space.URI}
        for key, value, limits in zip(("x", "y"), direction, (space.XRange, space.YRange)):
            if not limits.Min <= 0 <= limits.Max:
                raise ValueError("Camera velocity space cannot represent a neutral axis.")
            velocity[key] = .3 * (limits.Max if value > 0 else limits.Min if value < 0 else 0)
        self.ptz.ContinuousMove(ProfileToken=self.token, Velocity={"PanTilt": velocity}, Timeout=timedelta(seconds=1))

    def stop(self):
        self.ptz.Stop(ProfileToken=self.token, PanTilt=True, Zoom=False)

    def rest(self, previous=None):
        node = self.ptz.GetNode(NodeToken=self.node_token)
        if node.MaximumNumberOfPresets > 0:
            presets = self.ptz.GetPresets(ProfileToken=self.token)
            args = {"ProfileToken": self.token, "PresetName": "DeckDrive rest"}
            if (isinstance(previous, dict) and previous.get("camera") == self.identity
                    and previous.get("profile") == self.token and previous.get("preset_token")
                    and any(p.token == previous["preset_token"] for p in presets)):
                args["PresetToken"] = previous["preset_token"]
            token = self.ptz.SetPreset(**args)
            if not isinstance(token, str) or not token or not any(
                    p.token == token for p in self.ptz.GetPresets(ProfileToken=self.token)):
                raise ValueError("Camera did not confirm the saved rest preset. Rest was not saved locally.")
            return {"camera": self.identity, "profile": self.token, "preset_token": token}
        if not getattr(self.spaces, "AbsolutePanTiltPositionSpace", None):
            raise ValueError("Camera advertises neither presets nor absolute pan/tilt positioning; rest is unavailable.")
        position = self.position()
        self.validate_position(position)
        return {"camera": self.identity, "profile": self.token, "position": position}

    def recall(self, preset):
        if not isinstance(preset, dict) or preset.get("camera") != self.identity or preset.get("profile") != self.token:
            raise ValueError("Rest preset belongs to another camera/profile. Use Set rest.")
        if "preset_token" in preset:
            token = preset["preset_token"]
            if not isinstance(token, str) or not token or not any(
                    p.token == token for p in self.ptz.GetPresets(ProfileToken=self.token)):
                raise ValueError("Camera rest preset is missing. Use Set rest again.")
            self.ptz.GotoPreset(ProfileToken=self.token, PresetToken=token)
            return
        position = preset.get("position")
        if not isinstance(position, dict):
            raise ValueError("Invalid rest preset. Use Set rest.")
        self.validate_position(position)
        self.ptz.AbsoluteMove(ProfileToken=self.token, Position={"PanTilt": position})


class PtzWorker:
    """One worker, latest direction, one action slot; Stop invalidates both.

    The main thread only replaces immutable tuples and sets an event. Network I/O
    never owns a lock needed by the 20 Hz drive timer.
    """
    def __init__(self, config, storage, backend_factory=OnvifCamera):
        self.config, self.storage, self.factory = config, storage, backend_factory
        self.direction = ((0, 0), 0.0)
        self.action = None
        self.generation = 0
        self.closing = False
        self.failed = False
        self.results = Queue(maxsize=4)
        self.wake = threading.Event()
        self.thread = threading.Thread(target=self.run, name="camera-ptz", daemon=True)
        self.thread.start()

    def move(self, direction):
        self.direction = (direction, time.monotonic() + .3)
        self.wake.set()

    def request(self, action):
        if not self.closing and not self.failed:
            self.action = (self.generation, action)
            self.wake.set()

    def stop(self):
        self.direction = ((0, 0), 0.0)
        self.action = None
        self.generation += 1
        self.wake.set()

    def close(self):
        self.closing = True
        self.stop()

    def publish_error(self, exc):
        self.failed = True
        self.stop()
        self.publish("error", safe_error(exc, self.config))

    def publish(self, kind, message):
        try:
            self.results.put_nowait((kind, message))
        except Full:
            self.take_result()
            self.results.put_nowait((kind, message))

    def take_result(self):
        try:
            return self.results.get_nowait()
        except Empty:
            return None

    def run(self):
        backend = None
        moving = False
        stopped_generation = 0
        last_direction = (0, 0)
        next_move = 0
        verified = False
        origin = None
        handled_action = None
        try:
            while True:
                self.wake.wait(.05)
                self.wake.clear()
                generation = self.generation
                direction, expires = self.direction
                if time.monotonic() >= expires:
                    direction = (0, 0)
                if backend and (generation != stopped_generation or (moving and last_direction != (0, 0) and direction == (0, 0))):
                    try:
                        backend.stop()
                    except Exception as exc:
                        self.publish_error(exc)
                    moving = False
                    last_direction = (0, 0)
                    stopped_generation = self.generation
                if self.closing:
                    break
                action = self.action
                if action is handled_action:
                    action = None
                elif action:
                    handled_action = action
                if self.failed or (not action and direction == (0, 0)):
                    continue
                try:
                    if backend is None:
                        backend = self.factory(self.config)
                    # Setup can outlive a press: recheck cancellation and input freshness.
                    if generation != self.generation or self.closing:
                        continue
                    if action:
                        if action[0] != self.generation:
                            continue
                        if action[1] == "save":
                            backend.stop()
                            moving = False
                            from .camera_storage import StorageError
                            try:
                                previous = self.storage.load_rest()
                            except StorageError:
                                previous = None
                            preset = backend.rest(previous)
                            if generation == self.generation and not self.closing:
                                self.storage.save_rest(preset)
                                if self.storage.load_rest() != preset:
                                    raise StorageError("Local rest verification failed. Save was not confirmed.")
                                self.publish("saved", "Rest saved and local record verified; unverified on hardware")
                        elif action[1] == "recall":
                            preset = self.storage.load_rest()
                            if generation != self.generation or self.closing:
                                continue
                            moving = True
                            backend.recall(preset)
                            last_direction = (0, 0)
                            self.publish("accepted", "Rest request accepted; position unverified")
                    elif self.direction[0] != (0, 0) and time.monotonic() < self.direction[1]:
                        direction = self.direction[0]
                        if direction != last_direction or time.monotonic() >= next_move:
                            if not verified and backend.can_report_position:
                                current = backend.position()
                                if origin and backend.is_c207 and any(abs(current[k] - origin[k]) > 1e-5 for k in ("x", "y")):
                                    verified = True
                                if origin is None:
                                    origin = current
                            if generation != self.generation or self.closing or time.monotonic() >= self.direction[1]:
                                continue
                            moving = True  # A timeout does not prove the camera refused the request.
                            backend.move(direction)
                            last_direction = direction
                            next_move = time.monotonic() + .4
                            self.publish("verified" if verified else "accepted",
                                         "C207 reports changed pan/tilt" if verified else "Move accepted; position unverified")
                except Exception as exc:
                    self.publish_error(exc)
        finally:
            if backend and moving:
                try:
                    backend.stop()
                except Exception as exc:
                    self.publish_error(exc)
            self.config = None


class PtzInput:
    def __init__(self):
        self.blocked = True
        self.previous_x = False
        self.direction = (0, 0)

    def stop(self, worker):
        self.blocked = True
        self.direction = (0, 0)
        if worker:
            worker.stop()

    def feed(self, worker, direction, x, allowed):
        if not allowed:
            if not self.blocked or self.direction != (0, 0):
                self.stop(worker)
            self.previous_x = x
            return
        if self.blocked:
            if direction == (0, 0) and not x:
                self.blocked = False
                if worker:
                    worker.failed = False
            self.previous_x = x
            return
        if worker:
            if self.direction != (0, 0) and direction != self.direction:
                worker.stop()
            if direction != (0, 0):
                worker.move(direction)
            elif x and not self.previous_x:
                worker.request("recall")
        self.direction, self.previous_x = direction, x
