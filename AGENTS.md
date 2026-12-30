# DeckDrive coding guidance

Read README.md and docs/CUSTOMIZING.md before control changes. Keep the app Steam Deck-first at 1280×800 and cross-platform with PySide6 and pygame-ce. Do not install original pygame alongside pygame-ce.

## Protocol and control invariants

- Preserve legacy UDP to 192.168.4.1:4210 by default, exactly `left,right`, two decimal places, ASCII, no newline, headers or extra fields. Send at 20 Hz. Neutral is `0.00,0.00`.
- Existing ESP32 firmware owns its >300 ms packet timeout and 1500 microsecond neutral outputs. Do not remove or weaken it. Never claim the GUI has verified firmware or motor stopping.
- Startup is disarmed, networking off. Arming requires fresh centered input. Stops latch; focus/tab/controller/settings/profile changes and exit neutralize. A >=200 ms host-loop gap stops before resuming commands.
- Do not add a sender thread that replays cached throttle. Camera/telemetry work must not block input polling or the control timer.
- Calibration controls one output at a time, only while held and with centered fresh input. Ramp tests cap at 20 seconds; fixed retests cap at five. Edits and step changes never start a motor. All tests honor Maximum command and stop immediately on unsafe input.
- Presets never raise existing command limits, guess calibration or auto-arm. New protocols/channels require explicit adapters and matching receiver support.
- The usable-drive bar is a display scale, not measured speed. Preserve actual command text and the distinction between stopped and active minimum.

## Verification and delivery

Run `python -m unittest discover -s tests -v` with Qt offscreen when needed. Add meaningful fault/mapping tests for control changes. Tests use simulated input and loopback, never robot addresses. Check layout at 1280×800. Keep old profiles readable with safe defaults for new fields. Update README/VALIDATION for changed behavior and distinguish automated checks from hardware tests.

Do not change repository visibility, publish a release, or enable physical motor control unless explicitly requested. Do not overwrite user edits. Keep dependencies' licenses distinct from the project's MIT license.
