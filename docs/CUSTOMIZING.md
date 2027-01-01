# Adapting DeckDrive

DeckDrive is currently a two-output, center-neutral robot controller. Start with a saved profile if you only need different axis mappings, motor names, inversion, speed, deadzone, smoothing or starting thresholds. Use a fork for behavior or hardware changes. The owner plans public release later; repository access is currently private.

## Extension boundaries

| Change | Where to work | Compatibility requirement |
|---|---|---|
| New starter profile | `deckdrive/presets.py` | Never guess starting thresholds or raise an existing speed cap |
| Motor labels / settings | `Profile` in `deckdrive/core.py`, fields in `app.py` | Old profile JSON must load with defaults |
| Drive mixer | Pure logic in `core.py` | Preserve neutral, E-stop, stale-input stops and reversal behavior; test it independently |
| Different controller | `inputs.py` | Fresh polling, disconnect handling and explicit E-stop mapping |
| More motor channels | New profile/control model and transport adapter | Matching receiver packet parser, channel mapping and onboard watchdog; never silently append fields to legacy packets |
| Different ESC / servo | New validated output model | Document neutral, direction and range; do not assume bipolar ESC values fit position servos |
| Live video | `camera.py` and `camera_backend.py` isolated decoder process | Never block the 20 Hz control timer; bounded latest-frame mailbox, nonblocking GUI read; camera faults disarm but retain enabled UDP neutral; retries must not block controls |
| Camera pan/tilt and local login | `camera_ptz.py`, `camera_storage.py`, camera UI and input routing | Keep camera requests off the control timer; reject safety conflicts, cancel queued motion on Stop, never retry failed motion or alter motor/UDP state; separate login files from address/rest and redact authentication from errors |
| Verified connection / telemetry | Separate receiver and protocol version | Require actual acknowledgements; UDP send success is not a connection confirmation |

Keep the legacy adapter selectable for existing robots. Profile labels describe output roles; they do not rewire motors. The current twin-thruster preset is only a starting point for two independent reversible channels and does not implement depth or attitude control.

## Suggested development cycle

1. Copy/fork the repo and create a branch for your hardware.
2. Describe your controller, actuators, receiver firmware, exact protocol and neutral behavior. Include the existing working code.
3. Run preview first. Add tests for your mappings, ranges and failure cases, then run the entire test suite.
4. Check one unloaded actuator at a time. Verify E-stop, controller disconnect, app exit and receiver timeout before normal operation.
5. Update README and VALIDATION to distinguish simulated checks from actual hardware results. Keep changes in commits so they are easy to review and undo.

Run `python -m unittest discover -s tests -v` in the virtual environment. No automated test should command physical motors. Consult AGENTS.md before changing control behavior.

## Wiring builder

`hardware.py` validates classic ESP32 wiring; `wiring_ui.py` edits and exports it. `assets/esc_receiver.ino.template` is the optional receiver. Extra ESC motors follow existing left/right channels; separate controls require a new protocol. `input_map.py` stores observed button labels; X/D-pad additionally identify camera actions, always separate from drive assignments and checked against E-stop. See [firmware setup](FIRMWARE.md).
