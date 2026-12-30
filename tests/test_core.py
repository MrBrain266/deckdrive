import json
import math
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from deckdrive.core import Drive, Profile, Profiles, encode_packet
from deckdrive.transport import UdpTransport


class ControlTests(unittest.TestCase):
    def ready(self, **settings):
        drive = Drive(replace(Profile(), **settings))
        for i in range(12):
            drive.tick(i * .05, (0, 0))
        self.assertTrue(drive.arm(.55))
        return drive

    def test_exact_legacy_wire_format(self):
        self.assertEqual(encode_packet(.5, -.75), b"0.50,-0.75")
        self.assertEqual(encode_packet(0, 0), b"0.00,0.00")
        self.assertEqual(encode_packet(1, -1), b"1.00,-1.00")

    def test_reject_bad_commands(self):
        for value in (math.nan, math.inf, -math.inf, 1.1, -1.1):
            with self.assertRaises(ValueError):
                encode_packet(value, 0)

    def test_centered_dwell_required(self):
        d = Drive(Profile())
        self.assertFalse(d.arm(0))
        d.tick(0, (0, 0))
        self.assertFalse(d.arm(.1))
        d.tick(.05, (-1, 0))
        self.assertFalse(d.arm(.05))

    def test_stale_input_cannot_arm(self):
        d = self.ready()
        d.armed = False
        self.assertFalse(d.arm(.8))

    def test_original_axis_signs_and_speed(self):
        d = self.ready(speed=1, ramp_seconds=0)
        self.assertEqual(d.tick(.6, (-1, 1)), (1, -1))

    def test_deadzone_and_inversion(self):
        d = self.ready(invert_left=True, ramp_seconds=0)
        self.assertEqual(d.tick(.6, (-1, .1)), (-.35, 0))

    def test_ramp_and_immediate_center_stop(self):
        d = self.ready(speed=1, ramp_seconds=1)
        left, _ = d.tick(.6, (-1, 0))
        self.assertAlmostEqual(left, .05)
        self.assertEqual(d.tick(.65, (0, 0)), (0, 0))

    def test_reverse_passes_through_neutral(self):
        d = self.ready(speed=1, ramp_seconds=0)
        self.assertEqual(d.tick(.6, (-1, -1)), (1, 1))
        self.assertEqual(d.tick(.65, (1, 1)), (0, 0))
        self.assertEqual(d.tick(.7, (1, 1)), (-1, -1))

    def test_each_fault_latches_neutral(self):
        for kwargs in ({"stop_pressed": True}, {"connected": False}, {"active": False}):
            with self.subTest(kwargs=kwargs):
                d = self.ready(ramp_seconds=0)
                d.tick(.6, (-1, -1))
                self.assertEqual(d.tick(.65, (-1, -1), **kwargs), (0, 0))
                self.assertFalse(d.armed)
                self.assertEqual(d.tick(.7, (-1, -1)), (0, 0))

    def test_delay_and_nonfinite_latch_stop(self):
        for now, axes in ((.9, (-1, -1)), (.6, (math.nan, 0)), (.4, (0, 0))):
            d = self.ready(ramp_seconds=0)
            self.assertEqual(d.tick(now, axes), (0, 0))
            self.assertFalse(d.armed)

    def test_profile_validation(self):
        for setting in ({"speed": math.nan}, {"left_axis": 3}, {"port": 0},
                        {"host": "255.255.255.255"}, {"deadzone": 1}, {"invert_left": 1}):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                replace(Profile(), **setting).validate()


class StorageTests(unittest.TestCase):
    def test_roundtrip_multiple_profiles(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "profiles.json"
            store = Profiles(p)
            store.profiles["ROV"] = replace(Profile(), speed=.2, invert_left=True)
            store.selected = "ROV"
            store.save()
            loaded = Profiles(p)
            self.assertEqual(loaded.selected, "ROV")
            self.assertEqual(loaded.profiles, store.profiles)

    def test_corrupt_file_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "profiles.json"
            p.write_text("{bad json")
            store = Profiles(p)
            self.assertTrue(store.warning)
            self.assertEqual(p.read_text(), "{bad json")

    def test_replace_failure_keeps_previous_file(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "profiles.json"
            store = Profiles(p)
            store.save()
            original = p.read_bytes()
            with patch("deckdrive.core.os.replace", side_effect=OSError("disk error")):
                with self.assertRaises(OSError):
                    store.save()
            self.assertEqual(p.read_bytes(), original)


class TransportTests(unittest.TestCase):
    def test_destination_format_and_exit_neutral(self):
        with patch("deckdrive.transport.socket.socket") as factory:
            sock = factory.return_value
            sock.sendto.side_effect = lambda payload, address: len(payload)
            transport = UdpTransport(Profile())
            transport.send(.5, -.75)
            sock.sendto.assert_called_with(b"0.50,-0.75", ("192.168.4.1", 4210))
            self.assertEqual(transport.close(), [])
            self.assertEqual(sock.sendto.call_count, 4)
            for call in sock.sendto.call_args_list[1:]:
                self.assertEqual(call.args[0], b"0.00,0.00")
            sock.close.assert_called_once()

    def test_send_failure_still_closes(self):
        with patch("deckdrive.transport.socket.socket") as factory:
            sock = factory.return_value
            sock.sendto.side_effect = OSError("network down")
            transport = UdpTransport(Profile())
            self.assertEqual(len(transport.close()), 3)
            sock.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
