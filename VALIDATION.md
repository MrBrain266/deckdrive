# Validation — v0.4.3

## Standard at 30 updates/s

User-requested follow-up: Standard remains stream2 at 1280×720, with its cap increased from 15 to 30 updates/s. Matching Setup label and preset assertion updated. **131 passed, 0 failures, 1 POSIX permission skip** (132 tests run). Other quality presets, fullscreen/safety overlay, motor/UDP/arming/stops and stale threshold are unchanged. Actual 30 fps display performance remains unverified on the Deck.

## Standard at native stream2 resolution

132 Windows tests run: **131 passed, 0 failures, 1 POSIX permission skip**. Standard now targets 1280×720 on stream2 with its existing 15 updates/s cap. Updated existing preset/bounded-mailbox assertions and the real localhost H.264 test to use a 1280×720/30 fps source and verify 1280×720 output. Existing all-quality display/fullscreen/safety-overlay, motor/arming/UDP isolation and stale-video tests pass. Other quality presets and control/display logic are unchanged. New Standard preset performance on the Deck is not yet verified.

User-supplied probe results: stream1 is 1920×1080/30 fps H.264 at about 864 kbps; stream2 is 1280×720/30 fps H.264 at about 135 kbps. Both include PCM A-law 8 kHz mono audio. Standard previously downscaled stream2 to 640×360. Low stream1 bitrate is a likely contributor to soft 1080p detail, not a proven sole cause. See PROJECT.md for the user's confirmed hardware checks; earlier hardware-unverified statements below are historical.

## Native-size normal camera display

132 Windows tests run: **131 passed, 0 failures, 1 POSIX permission skip**. Added one test with four quality subcases: actual mailbox frames show their decoded dimensions in the panel, the normal painter destination matches decoded size even when the viewport is smaller, fullscreen fits the frame to the window, and restoring returns to decoded-size drawing. Existing fullscreen safety/state tests pass. Normal and fullscreen layouts inspected at 1280×800. The normal panel center-crops rather than shrinking; fullscreen retains the armed/E-stop overlay. Decode settings, quality choices, motor/UDP/arming/stops and the one-second stale threshold are unchanged. Physical Deck display remains unverified.

## Four quality choices, full-window feed and Ping/Loss overlay

131 Windows tests run: **130 passed, 0 failures, 1 POSIX permission skip**. Smoke startup/shutdown passed. New checks cover ordered quality choices and old-profile Standard/on defaults, all choices persisting and applying on the next connection attempt without changing drive/armed/output/UDP state, whole-window tap/resize/restore, the actual E-stop hit target and armed label over video, unchanged keyboard/controller stops and real page/focus stops. The existing one-second stale-frame checks still pass and their implementation was not changed.

Real synthetic 1920×1080 H.264 over localhost RTSP decoded to Medium 960×540, unchanged Higher 1280×720 and 1080p 1920×1080 with display FPS and the Qt control timer running. Existing Standard integration also passes. These tests do not establish Deck performance: the user reports Higher stalls, and Medium/1080p remain explicitly hardware-unverified. Normal/fullscreen/Setup renders inspected at 1280×800; E-stop stays visible and clickable.

Ping checks reject no reply, unreachable messages, summary-only output and replies from another address; matching echo replies alone supply RTT. Slow probes do not block the reader and old results expire. Actual localhost ICMP returned <1 ms; physical ESP32 ping and SteamOS ping availability remain unverified. All automated GUI tests substitute probes and never contact robot addresses. Loss remains unavailable, not zero: no confirmed path delivers the ESP32's serial-only counter, and sequenced app traffic was not introduced. That portion requires integration outside this camera-only change; no fabricated loss or probe-loss substitute is displayed.

## Standalone receiver sequence diagnostics

The supplied two-motor receiver is preserved separately in `firmware/DeckDriveReceiver/DeckDriveReceiver.ino`, with sequence parsing/counters and a one-second serial report. Host C++ execution tests the actual sketch using Arduino/Wi-Fi/servo stubs: legacy and sequence inputs, range/format rejection, gaps across timeout, duplicates/reordering, uint32 wrap, serial formatting/backpressure, unchanged delay and 300/301 ms timeout with 1500 µs output. Uses optional clang++, g++ or ziglang for host tests. No ESP32 compilation, flashing or hardware timing verification; the wiring-export template and app sender are unchanged.

## Rest and camera display follow-up

2027-01-01: **125 Windows tests run: 124 passed, 0 failures, 1 skipped** (actual POSIX 0600 enforcement, requiring Linux/SteamOS). Entrypoint smoke test passed. Drive, expanded video and Setup inspected at 1280×800 with E-stop visible; camera dialog remains 540×441.

Added native preset save/recall without absolute position support, owned-token reuse, unsupported/unconfirmed/missing preset errors, default absolute-space fallback, failed local save and successful readback-then-recall tests. The real onvif-python 0.4.7 client serializes GetNode/SetPreset/GetPresets/GotoPreset against localhost. Existing no-repeat, Stop, motor-isolation and privacy checks still pass.

Display tests cover old-profile defaults (overlay on, Standard), validation, persistence without saving pending motor edits, profile switching, unchanged drive instance/armed state/output/UDP packets with overlay and quality changes, deferred reconnect application and measured display FPS. Both bounded mailbox sizes are checked. A real spawned decoder receives synthetic 1280×720 H.264 over localhost RTSP while the Qt control timer runs. Standard's existing real-stream test also passes. No physical hardware contacted.

User reported the previous absolute-space Set rest error on C207. The new native-preset path is software-tested but **unverified on hardware**. Deck input, rest repeatability, Stop delivery, both quality modes/performance, overlay usability and Linux credential storage remain unverified. RTT/loss cannot be measured by the no-reply legacy protocol; the overlay is an honest unavailable indicator and README proposes a separate diagnostic echo endpoint. No receiver changes or telemetry measurement were implemented. Published C207 documentation does not establish an ONVIF spotlight command; actual capability discovery is pending, so no light toggle exists to exercise and automatic night vision is unchanged. All feature labels stay unverified until Deck testing.

## Camera pan/tilt and saved login

2027-01-01: **114 tests run on Windows: 113 passed, 0 failures, 1 skipped**. The skipped test checks actual POSIX `0600` permission enforcement; Linux/SteamOS was unavailable. A separate Windows test verifies chmod is requested before writing secret bytes. The original 89 tests remain passing.

New checks cover D-pad hats/button fallback, mapping conflicts, isolated hat-read faults, release/expired-input Stop, cancellation during initialization, close during an in-flight move, no failed-motion retries, one X action per press, local rest identity/range validation, motor/UDP/armed-state invariance, and a blocked PTZ worker while motor ticks and E-stop remain responsive. Storage checks cover independent IP/login files, Forget, partial-write cleanup and refusing application-folder storage.

The actual pinned onvif-python 0.4.7 client was exercised against a synthetic localhost SOAP camera: service/profile/capability discovery, ContinuousMove serialization, Stop, a refused move sent exactly once, preserved fault text and redacted credentials. Random test credentials were checked against captured output/logs and repository source/docs; no values leaked. Package metadata and the version-tagged license identify MIT. No physical camera or robot was contacted.

Normal and expanded Drive layouts were rendered and inspected at 1280×800 with the application stylesheet and synthetic video; armed state and E-stop remain visible. The setup dialog was inspected at 540×441. A long-error layout regression also checks the 1280×800 boundary; Windows offscreen testing loads the installed Segoe UI font explicitly.

Still unverified: Deck D-pad/X mappings, SteamOS installation, real C207 authentication/continuous movement/Stop/position reporting/absolute rest recall, and credential persistence/Forget/permissions on SteamOS. ONVIF home is unused and unverified. Device-reported position changes are not independent physical measurement. Network loss can prevent Stop delivery; the camera's requested one-second motion timeout is also hardware-unverified. Earlier video/dropout/motor/receiver hardware checks remain outstanding.

## Camera fullscreen

89 automated tests pass on Windows after both steps. Tests cover tap expand/restore with UDP on/off and armed/disarmed states, unchanged controller mapping and packets during toggles, continued stick output, on-screen/controller/Escape/Space stops, and real page/focus changes still disarming. Normal and expanded layouts were rendered and inspected at 1280×800 with a labeled synthetic frame; armed badge and E-stop remain visible. The offscreen renderer required loading the installed Segoe UI font explicitly; no app layout fix was needed. Physical Steam Deck touch and camera retry behavior remain hardware-unverified.

## Camera recovery

86 automated tests passed on Windows after Step 1. New tests cover three-second retry timing/repetition, recovery, cancellation/credential release, neutral on every 50 ms drive tick after loss, and fresh-centered deliberate re-arm. The synthetic localhost RTSP test also verifies that the real Qt timer continues sending mocked neutral packets after a stall. Calibration cannot restart while the active camera lacks fresh video. No physical robot or camera was contacted. Retry behavior and actual stopping remain hardware-unverified.

## Earlier local camera integration

Executed on Windows with Python 3.12.16, PySide6 6.12.1, pygame-ce 2.5.9 and PyAV 16.1.0: **82 automated tests passed**. The original 70 tests remain passing. Added checks cover credential escaping/non-persistence, bounded latest-frame delivery, nonblocking reads, camera connect/disconnect/failure stops, sanitized errors, timeout and shutdown.

A real spawned decoder received synthetic H.264 over RTSP/TCP from a localhost test server while the Qt control timer continued ticking. Pausing the stream cleared the image, disabled the mocked motor transport and terminated the camera worker. Tests never contacted a physical camera or robot. Drive and camera setup were rendered and inspected at 1280×800 (dialog 540×401).

Still unverified: SteamOS dependency installation, actual Tapo C207 authentication/playback, end-to-end video latency, physical disconnect behavior and offline ESP32 access-point capacity. The user reports initial Tapo setup complete. No camera credentials or network details are stored in project notes. The one-second stale check measures decoded frame arrival, not sensor capture age.

## Earlier verification

Executed on Windows with Python 3.12.16, PySide6 6.12.1 and **pygame-ce 2.5.9**. Original pygame was removed before testing. No commands were sent to a physical robot.

## Interface update

Robot cards, Controls and Setup replace the long settings page. The same fields and control state machine are retained. Every non-drive page is checked to neutralize and disarm. Robot-card shortcuts open the correct manual calibration channel without starting output. All five pages were rendered and inspected at 1280×800. The legacy protocol remains unchanged. A new optional firmware template supports exported wiring.

## Passed

- **70 automated tests** covering the exact legacy packet, input shaping, arming, latched stops, controller/focus/timing/network faults, neutral-on-exit, profile persistence, directional minimums and usable-drive display.
- New workflow coverage: four-step calibration stages then persists all four values; manual changes preserve other directions; review adjustment sends neutral; accepting never starts the next motor; incomplete sequences cannot save; profile/channel changes clear stale candidates; settings changes reset progress.
- Fixed-value retests send exactly the selected signed value on only one channel, honor the maximum, stop after five seconds and latch on focus/controller/stick/E-stop/timing/page faults. Ramp calibration retains the 20-second limit and release/drag-out behavior.
- Presets retain connection/E-stop settings, clear thresholds, never increase an existing speed cap, create distinct profile names, preserve old profiles and persist role labels.
- **Real Qt timer and localhost UDP:** 20 datagrams in 1.05 seconds. A deliberate 310 ms event-loop stall produced no background retransmission; on resume the first packet was neutral and the app remained disarmed.
- **Entrypoint smoke test:** preview opened and exited successfully with actual pygame-ce initialization, Qt startup, instance lock and shutdown.
- **Visual inspection:** actual dashboard, calibration and scrollable settings rendered at 1280×800. Screenshots are app renders in preview, not concept art. The logo loads from the bundled asset.

Tests use simulated input and mocked transports for fault coverage; the timing check uses localhost only. These results establish software behavior under test conditions, not actual motor stopping performance.

## Still required on the user's hardware

SteamOS dependency installation, Steam Input mappings, physical hot-unplug, touch release, Gaming Mode, suspend/resume, real Wi-Fi delivery and recovery, motor direction/starting thresholds, physical E-stop and battery disconnect, and the receiver's >300 ms neutral timeout on both ESC outputs.

The installed ESP32 firmware was not changed or flashed. The new exported firmware template has not been compiled or hardware-tested; generated-source tests do not establish hardware safety. Its supplied receiver accepts the preserved two-decimal CSV format. Verify the installed firmware's `motorPWM(0) == 1500` and onboard watchdog on the actual hardware. Follow README's first hardware check before driving.

## Current limits

All presets control only two independent center-neutral signed outputs. No weapon control, additional actuator channels, depth/attitude control or telemetry is implemented. Local RTSP video is implemented but physical Tapo/Deck playback is unverified. UDP has no acknowledgements, sequence numbers or receiver-side latched stop; outgoing sends cannot establish robot reception. Robot-only network recovery may resume commands while the sender remains armed; camera session failure disarms and retains already-enabled UDP neutral during retries. A crashed/frozen sender or lost link relies on the onboard watchdog. Calibration observes no motion automatically; the operator must assess results.

## Wiring editor and live input map

Tests cover wiring persistence, duplicate/reserved GPIO rejection, channel validation, source injection prevention, controller-specific button learning, ambiguous presses, disconnect clearing and identity-read failure disarming. Additional ESCs share one of the two channels; calibration moves every motor assigned to that channel. The wiring project is installation-wide and separate from drive profiles. No board is automatically flashed.

The wiring and input-learning dialogs were rendered and inspected. The input-map screenshot uses simulated readings, not a connected controller.

## Guided calibration presentation

Manual/full layouts inspected at 1280×800. Direction progress and manual selection are covered by a GUI test; existing hold/release, retest, timeout and fault tests pass. The animated touch cue uses the existing GUI refresh and sends no commands itself. No new hardware verification.

First-time guidance and simplified calibration labels: all 70 existing tests pass. Drive and both calibration modes rendered at 1280×800; redundant spin-box arrows removed. Control behavior unchanged.
