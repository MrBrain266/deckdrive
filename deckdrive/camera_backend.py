"""Isolated RTSP decoder; a bounded latest-frame mailbox, never a drive sender."""
from dataclasses import dataclass, field
import ipaddress
import multiprocessing as mp
import os
import re
import time
from urllib.parse import quote

WIDTH, HEIGHT = 1280, 720
FRAME_BYTES = WIDTH * HEIGHT * 3
QUALITY = {"standard": (1280, 720, 30), "medium": (960, 540, 20),
           "higher": (1280, 720, 30), "1080p": (1920, 1080, 30)}
OPENING, STREAMING, FAILED, MISSING_BACKEND, ENDED = range(5)


@dataclass
class CameraConfig:
    host: str
    username: str = field(repr=False)
    password: str = field(repr=False)
    stream: str = "stream2"
    port: int = 554
    quality: str = "standard"

    def validate(self):
        if self.quality not in QUALITY:
            raise ValueError("Choose a supported video quality.")
        # Accept only an address, never a URL, file path or embedded credentials.
        host = self.host.strip()
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            if not re.fullmatch(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", host):
                raise ValueError("Enter the camera IP address or hostname only.")
        if not self.username or not self.password:
            raise ValueError("Enter the local Camera Account username and password from Tapo.")
        if any(ord(c) < 32 for c in self.username + self.password):
            raise ValueError("Camera account fields cannot contain control characters.")
        if len(self.username) > 128 or len(self.password) > 256:
            raise ValueError("Camera account fields are too long.")
        if self.stream not in ("stream1", "stream2"):
            raise ValueError("Choose a supported Tapo stream.")
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("Invalid camera port.")
        return self

    def url(self):
        self.validate()
        return (f"rtsp://{quote(self.username, safe='')}:{quote(self.password, safe='')}"
                f"@{self.host.strip()}:{self.port}/{self.stream}")


class FrameMailbox:
    """One fixed-size RGB frame. The GUI never waits for the worker's lock."""
    def __init__(self, context, quality="standard"):
        self.width, self.height, self.fps = QUALITY[quality]
        self.pixels = context.RawArray("B", self.width * self.height * 3)
        self.meta = context.RawArray("d", 4)  # sequence, monotonic time, width, height
        self.lock = context.Lock()
        self.status = context.RawValue("i", OPENING)

    def publish(self, pixels, width, height, timestamp):
        if not (0 < width <= self.width and 0 < height <= self.height and len(pixels) == width * height * 3):
            raise ValueError("Invalid decoded frame size")
        with self.lock:
            memoryview(self.pixels).cast("B")[:len(pixels)] = pixels
            self.meta[1:] = timestamp, width, height
            self.meta[0] += 1
        self.status.value = STREAMING

    def read(self, previous_sequence):
        if not self.lock.acquire(False):
            return None
        try:
            sequence, timestamp, width, height = self.meta
            if sequence == previous_sequence or not sequence:
                return None
            width, height = int(width), int(height)
            pixels = bytes(memoryview(self.pixels).cast("B")[:width * height * 3])
            return sequence, timestamp, width, height, pixels
        finally:
            self.lock.release()


def decode_stream(config, mailbox):
    # Native library diagnostics can contain authenticated URLs. Never forward them.
    with open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
    try:
        import av
    except ImportError:
        mailbox.status.value = MISSING_BACKEND
        return
    av.logging.set_level(av.logging.PANIC)
    try:
        with av.open(config.url(), timeout=(5.0, 3.0), options={
            "rtsp_transport": "tcp", "fflags": "nobuffer", "flags": "low_delay",
        }) as container:
            video = container.streams.video[0]
            video.codec_context.thread_count = 1
            last_publish = 0.0
            for frame in container.decode(video):
                now = time.monotonic()
                if now - last_publish < 1 / mailbox.fps:
                    continue
                scale = min(mailbox.width / frame.width, mailbox.height / frame.height)
                width, height = max(1, int(frame.width * scale)), max(1, int(frame.height * scale))
                rgb = frame.reformat(width=width, height=height, format="rgb24")
                plane = rgb.planes[0]
                raw = bytes(plane)
                stride = plane.line_size
                packed = b"".join(raw[y * stride:y * stride + width * 3] for y in range(height))
                mailbox.publish(packed, width, height, time.monotonic())
                last_publish = now
        mailbox.status.value = ENDED
    except Exception:
        # No raw exception text: errors may embed camera credentials.
        mailbox.status.value = FAILED


class CameraSession:
    def __init__(self):
        self.context = mp.get_context("spawn")
        self.mailbox = FrameMailbox(self.context)
        self.process = None

    def start(self, config):
        config.validate()
        self.mailbox = FrameMailbox(self.context, config.quality)
        self.process = self.context.Process(target=decode_stream, args=(config, self.mailbox), daemon=True)
        self.process.start()

    def close(self):
        if self.process is not None:
            if self.process.is_alive():
                self.process.terminate()
            if self.process.pid is not None:
                self.process.join(timeout=0)  # Never wait on network/decode from the UI.

    def finished(self):
        return self.process is None or not self.process.is_alive()

    def reap(self):
        if self.process is not None and not self.process.is_alive():
            if self.process.pid is not None:
                self.process.join(timeout=0)
            self.process.close()
            self.process = None
            return True
        return self.process is None
