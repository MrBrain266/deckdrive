# DeckDrive — Project Handoff
Updated 2027-01-01 • v0.4.3 • Private; release only with explicit authorization.

## Goal and baseline
Steam Deck-first Windows/Linux robot control with Python/PySide6 and pygame-ce; classic ESP32, two reversible ESC channels (original GPIO 25/26), mirrored motors supported. Profiles, input shaping, hold-to-run calibration, controller display/label learning, wiring editor and firmware export are implemented.
Tapo C207 RTSP preview uses an isolated decoder process and bounded latest-frame mailbox. Address/quality save locally; Camera Account credentials stay in memory.
Step 1 camera recovery/neutral UDP is on main at a30b99c; step 2 same-page camera expansion at 8ed19d2. Prior validation: 89 Windows automated tests passed; synthetic-video layouts inspected at 1280×800. No new tests run for this planning task.

## Safety contract
Preserve 20 Hz legacy UDP, ASCII left,right, two decimals, no newline; neutral 0.00,0.00. Default negative axes 1/3. Receiver owns >300 ms timeout/1500 µs neutral. Startup disarmed/network off; arm requires fresh centered input. E-stop/controller/focus/page/settings changes stop and latch; exit sends three neutrals; host gaps ≥200 ms disarm. Never replay cached throttle. Calibration ramp ≤20 s/retest ≤5 s; release/fault stops.
Camera setup/manual connect/disconnect disables UDP and disarms. Video loss disarms/cancels calibration but keeps enabled UDP sending neutral; >1 s stale video clears the image. Retry after 3 s; no automatic re-arm. Missing fresh video blocks arm/calibration. UDP sends do not prove reception or stopping.

## Current task and next step
Proposed, UNBUILT, awaiting approval: C207 ONVIF pan/tilt using held D-pad, release Stop, X single-press local rest recall, and Set rest. Proposed client onvif-python 0.4.7 (MIT). Check live input conflicts; never remap E-stop/sticks/arming. Use a bounded background worker, existing session credentials, capability-checked position save/absolute recall, no ONVIF home command or automatic motion retries. Store rest only in user config. Preserve existing motor/UDP/arming/stop behavior.
Next: approve proposed files/behavior before implementation; then simulated invariance, release/recall, failure and credential tests. PTZ and Deck D-pad/X must be labelled unverified on hardware.

## Hardware status and remaining work
User reports video works with low perceived delay but drops on stick movement; camera/ESP32 have separate batteries. Dropout cause, measured latency, retries, Deck touch/mappings, network reliability and stopping remain unverified. Exported firmware remains uncompiled/unflashed/unverified. Sanitized dropout logging remains planned, for testing, and unbuilt.
Remaining: safe Git updater/ZIP migration, component cards, explicit firmware for independent channels/C5, conflict-aware actions, portable templates before possible Steam/Workshop. Pi camera/trackpads deferred; gyro/rear buttons, rumble and ROG Ally unresolved.

## Working agreement
Repo Markdown is authoritative; Mote connected. After changes/decisions/tasks, update only changed records and keep this handoff under one page; commit and report hash. Read Mote entries before versioned writes. Never record credentials, Wi-Fi details or private login. Mark hardware uncertainty; separate branches for concurrent work. Details: README, VALIDATION, AGENTS and docs/.
