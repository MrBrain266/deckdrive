import unittest
from dataclasses import replace
from deckdrive.core import Profile, usable_output, encode_packet


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.profile = replace(Profile(), left_forward_min=.32, left_reverse_min=.18,
                               right_forward_min=.30, right_reverse_min=.16)

    def test_minimum_is_zero_but_not_neutral(self):
        for side, command in (("left", .32), ("left", -.18), ("right", .30), ("right", -.16)):
            self.assertEqual(usable_output(self.profile, side, command), (0, "at minimum"))
        self.assertEqual(usable_output(self.profile, "left", 0), (0, "stopped"))

    def test_midpoint_and_maximum(self):
        for side, lo in (("left", .32), ("right", .30)):
            self.assertAlmostEqual(usable_output(self.profile, side, (lo+.35)/2)[0], .5)
            self.assertAlmostEqual(usable_output(self.profile, side, .35)[0], 1)
        self.assertAlmostEqual(usable_output(self.profile, "left", -.265)[0], -.5)
        self.assertEqual(usable_output(self.profile, "left", -.35)[0], -1)

    def test_zero_span_and_below_minimum(self):
        self.assertEqual(usable_output(replace(self.profile, speed=.32), "left", .32)[1],
                         "fixed output — no range")
        self.assertEqual(usable_output(self.profile, "left", .1), (0, "below minimum"))
        self.assertEqual(usable_output(Profile(speed=0), "left", 0), (0, "stopped"))

    def test_display_does_not_change_packet(self):
        before = encode_packet(.32, -.16)
        usable_output(self.profile, "left", .32)
        usable_output(self.profile, "right", -.16)
        self.assertEqual(encode_packet(.32, -.16), before)
        self.assertEqual(before, b"0.32,-0.16")
