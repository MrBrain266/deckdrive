# Validation — v0.2.1

Usable-drive display update: **45 automated checks pass**, including minimum-to-zero mapping, forward/reverse midpoint and maximum scaling, neutral versus active minimum labels, zero-width ranges, and unchanged packet values. The display uses each motor's directional minimum and the configured maximum; calibration continues to show actual commands. Tests still run with the existing Windows pygame environment, not live Deck hardware.

Calibration update: **41 automated checks pass** on the existing Windows Python 3.12 / PySide6 6.12.1 / pygame 2.6.1 test environment. New coverage includes four independent minimums, inversion, old-profile defaults, maximum limits, centered neutral, reversal, one-channel calibration, wire-resolution readings, hold release, drag-out without reentry restart, E-stop, focus/controller/stick/timing interruption, 20-second test cutoff, preview lockout and saving thresholds. The actual Calibration tab was rendered and inspected at 1280 × 800. No live motor tests were performed here. pygame-ce and Steam Deck-specific behavior still require hardware verification.

## Original milestone checks

Executed on the available Windows host using Python 3.12, PySide6 6.12.1 and pygame 2.6.1.

Installation follow-up: requirements now use pygame-ce and binary-only packages after the user's Steam Deck attempted a pygame source build and failed because gcc was unavailable. The results below predate that dependency switch. A new pygame-ce test installation was blocked by this environment's network restrictions; its runtime and physical controller behavior remain pending verification. The app's Python imports and robot protocol are unchanged.

## Passed

- **27 automated tests**: exact two-decimal UDP bytes, range/nonfinite rejection, stick signs, speed limit, deadzone, motor inversion, ramp, immediate neutral, reversal through neutral, centered arming dwell, stale-input rejection, E-stop/controller/focus/timing faults, profile validation and round trip, preservation after failed writes, neutral bursts, shutdown, network faults, profile/settings changes, preview isolation and explicit re-arming.
- **Real localhost UDP**: received `0.50,-0.75` and all three `0.00,0.00` exit datagrams from the production transport. No packets were sent to the robot.
- **Real Qt timer and localhost UDP**: 21 datagrams in a 1.05-second observation, consistent with 20 Hz. A deliberate 310 ms event-loop stall produced no background retransmission. On resume the first packet was neutral and the state remained disarmed.
- **Entrypoint smoke test**: `python -m deckdrive --smoke-test` opened headlessly and exited successfully, exercising actual pygame initialization, Qt startup, instance locking and shutdown with UDP disabled.
- **Visual inspection**: dashboard and scrollable settings rendered at 1280 × 800. `dashboard.png` is a render of the actual application in preview mode, not a concept mockup.

Tests in `tests/` use injected controller input and mocked transport for deterministic fault coverage. The separate real UDP checks above used loopback only. Automated checks establish software behavior under these conditions, not physical stopping performance.

## Pending on the user's hardware

- SteamOS installation, Gamepad layout and physical axis/button mapping.
- Physical controller hot-unplug behavior and Steam Deck suspend/resume.
- Real Wi-Fi packet delivery and latency, including reconnect behavior.
- ESP32 `motorPWM(0) == 1500`, actual onboard timeout and both ESC outputs.
- Real motor direction, neutral, E-stop and power-disconnect tests.
- Gaming Mode and other Linux distributions.

The existing ESP32 firmware was not edited or flashed. Its supplied receiver accepts the app's exact legacy packet format. The 300 ms timeout remains an onboard responsibility; this app cannot certify that firmware is installed or that the motor hardware stops as intended. Follow the first hardware check in `README.md` before driving.

## Scope boundaries

Live video and telemetry are not implemented yet. The camera module is a placeholder with a separate extension boundary. The legacy protocol has no acknowledgement, sequence counter, authentication, or receiver-side latched stop; this milestone intentionally preserves compatibility. Normal exit and E-stop send neutral, but delivery is not guaranteed over UDP. Do not run another sender concurrently.
