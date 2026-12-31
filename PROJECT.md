# DeckDrive — Project Handoff
Updated 2026-12-31 • v0.4.3 • Private repository; release requires explicit authorization.

## Goal and hardware
Steam Deck-first Windows/Linux robot control using Python/PySide6 and pygame-ce. Classic ESP32 DevKit, two reversible ESC channels (original GPIO 25/26); additional motors may mirror either channel. Tapo C207 received; user reports initial setup complete.

## Implemented and verified
Profiles, limits/deadzone/inversion/smoothing, full/manual hold-to-run calibration, ±0.01 adjustment/retesting, organized pages, controller display/button-label learning, GPIO editing and Arduino export. First-use guidance and guided calibration remain.
**New:** in-app Tapo camera setup, RTSP/TCP preview, quality selection, disconnect and stale-feed handling. Decode runs in an isolated process with one bounded latest-frame mailbox. Local account credentials are session-only; address/quality are saved locally.
**89 automated tests passed on Windows**, including synthetic localhost RTSP decoding while the control timer runs, fault/timeout stops and credential handling. Preview launch passed; Drive/setup inspected at 1280×800.
**User-reported:** video plays with low perceived delay but drops when sticks move, sometimes before motor testing; camera/ESP32 use separate batteries. **Hardware-unverified:** dropout cause, measured latency, network reliability and stopping. Exported firmware remains uncompiled/unflashed/unverified.

## Safety contract
Preserve legacy 20 Hz UDP: ASCII `left,right`, two decimals, no newline; neutral `0.00,0.00`. Default negative axes 1/3, range −1…+1. Receiver owns >300 ms timeout and 1500 µs neutral. Startup disarmed/network off; arming needs centered fresh input. E-stop/controller/focus/page/settings changes stop and latch; exit sends three neutrals; host gaps ≥200 ms disarm. Never replay cached throttle. Calibration caps: ramp 20 s, retest 5 s; release/fault stops all motors sharing the channel.
Camera setup/manual connect/disconnect disables UDP and disarms. Camera failure disarms/cancels calibration but retains enabled UDP neutral at 20 Hz; >1 s without fresh decoded video clears the image. Failed attempts retry after 3 s until video returns or the session closes; credentials stay in session memory. Active sessions without fresh video block arm/calibration; recovery requires deliberate fresh-centered re-arm. Decoded freshness is not measured capture latency. UDP sends do not prove reception or stopping.

## Last task and next step
Completed in order: (1) approved camera-loss-only UDP exception, reconnecting status, cancellable nonblocking retries and session-only credentials; (2) tap video or Expand/Restore to toggle fullscreen inside the existing Drive page. Armed state/E-stop stay visible; input, UDP and mapping unchanged. Real page/focus changes still disarm. camera.py/app.py changed; presentation.py did not need changes.
89 automated tests pass, including retries/cancellation, continued neutral sends, fresh-centered re-arm, fullscreen arm/UDP invariance, stick/E-stop operation and real page-change stops. Both layouts inspected at 1280×800 with synthetic video.
Next: hardware-check recovery/re-arm and Steam Deck touch/fullscreen with motor power disconnected, then isolate the reported stick-correlated dropouts. Retry, touch, dropout cause, latency, network reliability and actual stopping remain hardware-unverified. Existing stale threshold unchanged; sanitized logging remains planned/unbuilt.

## Remaining direction
Safe Git updater/ZIP migration; component cards for Drivetrain, Camera, Motor and Servo; explicit adapters/tested firmware for independent channels/C5; hold/toggle/multiple actions with conflict handling, constrained scripts later. Portable templates before possible Steam/Workshop. Raspberry Pi camera/trackpads deferred; gyro/rear buttons, rumble and ROG Ally unresolved.

## Working agreement
Details: README, VALIDATION, AGENTS, docs/, and deckdrive/ modules. Keep milestones focused, explanations concise, safety intact; prefer mockups before major redesigns. Repo Markdown is authoritative; Mote is connected, Obsidian/shared chats are not.
After changes/decisions/tasks: keep this file under one page, commit with a short message, report hash plus one-line update; read affected Mote entries and use current versions. Update only changed entries. Exclude credentials, Wi-Fi details/private login; label hardware uncertainty. If GitHub commit fails, provide the updated text. Use separate branches for concurrent work.
