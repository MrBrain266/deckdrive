# DeckDrive — Project Handoff
Updated 2026-12-31 • v0.4.3 • Private repository; release requires explicit authorization.

## Goal and hardware
Steam Deck-first Windows/Linux robot control using Python/PySide6 and pygame-ce. Classic ESP32 DevKit, two reversible ESC channels (original GPIO 25/26); additional motors may mirror either channel. Tapo C207 received; user reports initial setup complete.

## Implemented and verified
Profiles, limits/deadzone/inversion/smoothing, full/manual hold-to-run calibration, ±0.01 adjustment/retesting, organized pages, controller display/button-label learning, GPIO editing and Arduino export. First-use guidance and guided calibration remain.
**New:** in-app Tapo camera setup, RTSP/TCP preview, quality selection, disconnect and stale-feed handling. Decode runs in an isolated process with one bounded latest-frame mailbox. Local account credentials are session-only; address/quality are saved locally.
**82 automated tests passed on Windows**, including synthetic localhost RTSP decoding while the control timer runs, fault/timeout stops and credential handling. Preview launch passed; Drive/setup inspected at 1280×800.
**User-reported:** video plays with low perceived delay but drops when sticks move, sometimes before motor testing; camera/ESP32 use separate batteries. **Hardware-unverified:** dropout cause, measured latency, network reliability and stopping. Exported firmware remains uncompiled/unflashed/unverified.

## Safety contract
Preserve legacy 20 Hz UDP: ASCII `left,right`, two decimals, no newline; neutral `0.00,0.00`. Default negative axes 1/3, range −1…+1. Receiver owns >300 ms timeout and 1500 µs neutral. Startup disarmed/network off; arming needs centered fresh input. E-stop/controller/focus/page/settings changes stop and latch; exit sends three neutrals; host gaps ≥200 ms disarm. Never replay cached throttle. Calibration caps: ramp 20 s, retest 5 s; release/fault stops all motors sharing the channel.
Camera setup/connect/disconnect/failure disables motor UDP and disarms; >1 s without fresh decoded video clears the image. Reconnect/re-arm are manual. Decoded freshness is not measured capture latency. UDP sends do not prove reception or stopping.

## Last task and next step
Reviewed latest v0.4.3 at 33ce603 (camera code 2aa01da); no application changes. Step 1 awaits diff approval: camera loss disarms but preserves already-enabled UDP neutral at 20 Hz; nonblocking retries every 3 s until video returns or session closes; show reconnecting, retain credentials only in session memory, and require deliberate re-arm with fresh centered input after recovery. Existing local camera.json remains address/quality only. Test retries/cancellation and continued neutral sends. Existing stale-video threshold remains unchanged.
Step 2 follows Step 1: tap video to expand within the same Drive page, tap again to restore; keep armed state/E-stop visible, controller input and UDP unchanged. Proposed files: camera.py/app.py and tests; presentation.py only if styling needs it. Test arm/UDP invariance and real page-change disarm. Fullscreen is a layout change, never a bypass of page-change stops.
Safety conflict flagged: handoff camera-failure UDP shutdown needs an explicit exception; ordinary stop() already retains UDP. Preserve all other stop paths, motor mapping and protocol. Retry behavior, fullscreen/Steam Deck touch, dropout cause, network reliability and motor stopping remain hardware-unverified. Earlier false-stale reproduction and planned sanitized logging remain recorded in Mote; logging is unbuilt.

## Remaining direction
Safe Git updater/ZIP migration; component cards for Drivetrain, Camera, Motor and Servo; explicit adapters/tested firmware for independent channels/C5; hold/toggle/multiple actions with conflict handling, constrained scripts later. Portable templates before possible Steam/Workshop. Raspberry Pi camera/trackpads deferred; gyro/rear buttons, rumble and ROG Ally unresolved.

## Working agreement
Details: README, VALIDATION, AGENTS, docs/, and deckdrive/ modules. Keep milestones focused, explanations concise, safety intact; prefer mockups before major redesigns. Repo Markdown is authoritative; Mote is connected, Obsidian/shared chats are not.
After changes/decisions/tasks: keep this file under one page, commit with a short message, report hash plus one-line update; read affected Mote entries and use current versions. Update only changed entries. Exclude credentials, Wi-Fi details/private login; label hardware uncertainty. If GitHub commit fails, provide the updated text. Use separate branches for concurrent work.
