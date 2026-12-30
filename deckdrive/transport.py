"""One-way legacy UDP. A successful send is NOT a robot acknowledgement."""
import socket
from .core import encode_packet


class UdpTransport:
    def __init__(self, profile):
        self.profile = profile.validate()
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.setblocking(False)

    def send(self, left, right):
        payload = encode_packet(left, right)
        sent = self.socket.sendto(payload, (self.profile.host, self.profile.port))
        if sent != len(payload):
            raise OSError("Incomplete UDP send")

    def neutral(self):
        errors = []
        for _ in range(3):
            try:
                self.send(0.0, 0.0)
            except OSError as exc:
                errors.append(str(exc))
        return errors

    def close(self):
        try:
            return self.neutral()
        finally:
            self.socket.close()
