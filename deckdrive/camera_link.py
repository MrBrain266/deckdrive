"""Read-only ICMP measurements for the camera overlay; no motor/UDP dependencies."""
import ipaddress
import os
import re
import subprocess
import threading
import time


def probe_ping(host):
    host = str(ipaddress.IPv4Address(host))
    command = ["ping", "-n", "1", "-w", "1000", host] if os.name == "nt" else [
        "ping", "-n", "-c", "1", "-W", "1", host]
    try:
        reply = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=1.5,
                               env={**os.environ, "LC_ALL": "C"},
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if reply.returncode != 0:
        return None
    # Require an actual echo-reply line, not a summary, send result or wall-clock duration.
    for line in reply.stdout.splitlines():
        if host not in re.findall(r"\b\d+\.\d+\.\d+\.\d+\b", line):
            continue
        if not re.search(r"\bttl[= ]\d+", line, re.I):
            continue
        match = re.search(r"\btime([=<])([0-9]+(?:\.[0-9]+)?)\s*ms\b", line, re.I)
        if match:
            return ("<" if match[1] == "<" else "") + match[2] + " ms"
    return None


class PingMonitor:
    def __init__(self, host):
        self.host = host
        self.result = (0.0, None)
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.run, name="camera-ping", daemon=True)
        self.thread.start()

    def run(self):
        while not self.stopped.is_set():
            started = time.monotonic()
            try:
                value = probe_ping(self.host)
            except Exception:
                value = None
            self.result = (time.monotonic(), value)
            self.stopped.wait(max(0, 1 - (time.monotonic() - started)))

    def text(self):
        timestamp, value = self.result
        return value if value is not None and time.monotonic() - timestamp <= 2.5 else "unavailable"

    def close(self):
        self.stopped.set()
