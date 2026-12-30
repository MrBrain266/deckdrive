"""Starting configurations for the existing two independent signed outputs.

Presets never assume calibration values and never enable networking or arm.
Add other hardware protocols as separate adapters, not extra legacy CSV fields.
"""
from dataclasses import dataclass, replace
from .core import Profile


@dataclass(frozen=True)
class Preset:
    name: str
    description: str
    profile: Profile


PRESETS = (
    Preset("Battle bot • drive only", "Two independent drive motors. No weapon control. Calibrate each motor before driving.",
           Profile(left_label="Left drive", right_label="Right drive", speed=.35, ramp_seconds=.5)),
    Preset("Camera rover", "Gentler ramps for two-wheel or tracked camera rovers. Camera integration comes later.",
           Profile(left_label="Left wheel / track", right_label="Right wheel / track", speed=.35, ramp_seconds=.8)),
    Preset("Twin thruster • surface test", "Two independent reversible thrusters only. No depth control; use a suitable tether/network for an ROV.",
           Profile(left_label="Port thruster", right_label="Starboard thruster", speed=.35, ramp_seconds=1.0)),
    Preset("Custom two-channel", "Name each output and choose its controller axis and inversion in Settings. Both outputs must accept center-neutral signed commands.",
           Profile(left_label="Motor A", right_label="Motor B")),
)


def make_preset(index, current):
    """Retain connection and E-stop mapping; do not raise the user's speed cap."""
    p = PRESETS[index].profile
    return replace(p, host=current.host, port=current.port, stop_button=current.stop_button,
                   speed=min(current.speed, p.speed)).validate()
