# DeckDrive — Project Handoff
Updated 2027-01-01 • v0.4.3 • Private; release only with explicit authorization.

## Goal and baseline
Steam Deck-first Windows/Linux robot control with Python/PySide6 and pygame-ce; classic ESP32, two reversible ESC channels (original GPIO 25/26), mirrored motors supported. Profiles, input shaping, hold-to-run calibration, controller display/label learning, wiring editor and firmware export are implemented.
Tapo C207 RTSP preview uses an isolated decoder process and bounded latest-frame mailbox. Address/quality, username, password and rest preset use separate local files outside the app; password creation requests Linux 0600. Forget deletes both login files; IP edits retain login.
Camera recovery/neutral UDP: a30b99c; same-page expansion: 8ed19d2. PTZ implementation validation: 114 Windows tests run, 113 passed, 0 failures, 1 POSIX-permission test skipped. Normal/expanded layouts inspected at 1280×800; setup at 540×441.

## Safety contract
Preserve 20 Hz legacy UDP, ASCII left,right, two decimals, no newline; neutral 0.00,0.00. Default negative axes 1/3. Receiver owns >300 ms timeout/1500 µs neutral. Startup disarmed/network off; arm requires fresh centered input. E-stop/controller/focus/page/settings changes stop and latch; exit sends three neutrals; host gaps ≥200 ms disarm. Never replay cached throttle. Calibration ramp ≤20 s/retest ≤5 s; release/fault stops.
Camera setup/manual connect/disconnect disables UDP and disarms. Video loss disarms/cancels calibration but keeps enabled UDP sending neutral; >1 s stale video clears the image. Retry after 3 s; no automatic re-arm. Missing fresh video blocks arm/calibration. UDP sends do not prove reception or stopping.

## Current task and next step
Implemented (software), approved in this task: held D-pad pan/tilt, release/lifecycle Stop, learned X single-press local rest recall and Set rest. Pinned onvif-python 0.4.7 (MIT); one background worker, bounded pending commands, fresh-input lease, one-second camera/request timeout, capability/range/identity checks. No home command or automatic failed-motion retry. Mapping conflicts rejected without remapping safety inputs. Camera actions preserve motors/UDP/arming. Errors preserve camera fault details with authentication redacted; storage errors stay distinct.
Next: verify Deck D-pad/X, C207 authentication/movement/Stop/position/rest, and credential storage/Forget/0600 on SteamOS. All remain hardware-unverified. A successful SOAP response alone does not verify movement. Local SOAP fault/privacy tests and simulated control checks pass.

## Hardware status and remaining work
User reports video works with low perceived delay but drops on stick movement; camera/ESP32 have separate batteries. Dropout cause, measured latency, retries, Deck touch/mappings, network reliability and stopping remain unverified. Exported firmware remains uncompiled/unflashed/unverified. Sanitized dropout logging remains planned, for testing, and unbuilt.
Remaining: safe Git updater/ZIP migration, component cards, explicit firmware for independent channels/C5, conflict-aware actions, portable templates before possible Steam/Workshop. Pi camera/trackpads deferred; gyro/rear buttons, rumble and ROG Ally unresolved.

## Working agreement
Repo Markdown is authoritative; Mote connected. After changes/decisions/tasks, update only changed records and keep this handoff under one page; commit and report hash. Read Mote entries before versioned writes. Never record credentials, Wi-Fi details or private login. Mark hardware uncertainty; separate branches for concurrent work. Details: README, VALIDATION, AGENTS and docs/.
