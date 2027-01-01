# DeckDrive — Project Handoff
Updated 2027-01-01 • v0.4.3 • Private; release only with explicit authorization.

## Goal and baseline
Steam Deck-first Windows/Linux robot control with Python/PySide6 and pygame-ce; classic ESP32, two reversible ESC channels (original GPIO 25/26), mirrored motors supported. Profiles, input shaping, hold-to-run calibration, controller display/label learning, wiring editor and firmware export are implemented.
Tapo C207 RTSP preview uses an isolated decoder process and bounded latest-frame mailbox. Quality/overlay are profile settings; address, username, password and rest preset use separate local files outside the app. Password creation requests Linux 0600. Forget deletes both login files; IP edits retain login.
Camera recovery/neutral UDP: a30b99c; same-page expansion: 8ed19d2; initial PTZ: 1dabb90. Current validation: 125 Windows tests run, 124 passed, 0 failures, 1 POSIX-permission test skipped. Smoke test passed. Drive/expanded/Setup inspected at 1280×800; camera dialog at 540×441.

## Safety contract
Preserve 20 Hz legacy UDP, ASCII left,right, two decimals, no newline; neutral 0.00,0.00. Default negative axes 1/3. Receiver owns >300 ms timeout/1500 µs neutral. Startup disarmed/network off; arm requires fresh centered input. E-stop/controller/focus/page/settings changes stop and latch; exit sends three neutrals; host gaps ≥200 ms disarm. Never replay cached throttle. Calibration ramp ≤20 s/retest ≤5 s; release/fault stops.
Camera setup/manual connect/disconnect disables UDP and disarms. Video loss disarms/cancels calibration but keeps enabled UDP sending neutral; >1 s stale video clears the image. Retry after 3 s; no automatic re-arm. Missing fresh video blocks arm/calibration. UDP sends do not prove reception or stopping.

## Current task and next step
User reports C207 Set rest failed with an unsupported absolute position space. Implemented: prefer advertised native SetPreset/GetPresets/GotoPreset, save its camera/profile/token locally and read back before success. Reuse only the locally owned token. Absolute fallback uses the camera's declared default when status omits its space; unsupported cameras report rest unavailable. X remains single-press; no home command. Held D-pad/Stop/mapping safety and onvif-python 0.4.7 (MIT) remain unchanged.
Implemented: Setup profile preferences, overlay on and Standard by default; Higher uses stream1/up to 1280×720/30 updates/s, Standard stream2/640×360/15. Apply on reconnect; display FPS measured about once per second. Before editing, confirmed both former stream choices decoded to 640×360/15. These display edits preserve armed state, UDP and motor output; existing page/focus/motor-setting stops remain.
Protocol limit: RTT/loss unavailable because ESP32 sends no replies. Overlay states this; README proposes a separate 1 Hz diagnostic echo endpoint that cannot refresh the motor watchdog. No measurement or firmware change implemented. C207 spotlight exists, but published ONVIF documentation establishes no spotlight command; physical capability discovery pending. No light toggle/setting or night-vision control added.
All new features stay labeled unverified on hardware until tested on Deck, even after device-reported movement. Next: verify native rest, Deck D-pad/X, C207 Stop, quality/performance/overlay, spotlight capabilities and SteamOS credential storage/Forget/0600. Local SOAP, synthetic RTSP and motor-isolation checks pass; no physical camera/robot contacted.

## Hardware status and remaining work
User reports video works with low perceived delay but drops on stick movement; camera/ESP32 have separate batteries. Dropout cause, measured latency, retries, Deck touch/mappings, network reliability and stopping remain unverified. Exported firmware remains uncompiled/unflashed/unverified. Sanitized dropout logging remains planned, for testing, and unbuilt.
Remaining: safe Git updater/ZIP migration, component cards, explicit firmware for independent channels/C5, conflict-aware actions, portable templates before possible Steam/Workshop. Pi camera/trackpads deferred; gyro/rear buttons, rumble and ROG Ally unresolved.

## Working agreement
Repo Markdown is authoritative; Mote connected. After changes/decisions/tasks, update only changed records and keep this handoff under one page; commit and report hash. Read Mote entries before versioned writes. Never record credentials, Wi-Fi details or private login. Mark hardware uncertainty; separate branches for concurrent work. Details: README, VALIDATION, AGENTS and docs/.
