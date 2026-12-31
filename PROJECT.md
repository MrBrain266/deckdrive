# DeckDrive — Project Handoff
Updated: 2026-12-31 | Latest packaged version: v0.4.2 | Repository private; release requires explicit authorization.

## Goal and current state
Steam Deck-first Windows/Linux robot control for drive robots, camera rovers and ROVs, using Python/PySide6 and pygame-ce. Current hardware: classic ESP32 DevKit, two reversible ESC channels (original GPIO 25/26); additional motors may mirror either channel.

Implemented: profiles, limits/deadzone/inversion/smoothing, full/manual hold-to-run calibration, ±0.01 adjustment/retesting, organized pages, live sticks/button-label learning, GPIO editing and Arduino export. v0.4.2 adds first-use guidance, find → test → save calibration instructions, progress/animated hold cue and removes duplicate value-box arrows.

Verification reported in the prior handoff: 70 automated tests passed; layouts inspected at 1280×800. Not rerun for this documentation change. Exported firmware is **uncompiled, unflashed and hardware-unverified**. Deck touch/mappings, disconnects, suspend and actual stopping remain **unverified on hardware**. No confirmed outstanding software bug; UX feedback continues.

## Safety contract
Preserve legacy UDP at 20 Hz: ASCII `left,right`, two decimals, no newline; neutral `0.00,0.00`. Default negative axes 1/3 span −1…+1. Receiver owns >300 ms valid-packet timeout and 1500 µs neutral (50 Hz; 1320–1680 µs endpoints; 0.10 deadzone). Startup disarmed/network off; arming needs centered fresh input. E-stop and controller/focus/page/settings changes stop and latch; exit sends three neutrals; host gaps ≥200 ms disarm. Never replay cached throttle. Calibration respects command caps, ramp ≤20 s/retest ≤5 s; release/fault stops every motor sharing the channel. UDP has no acknowledgements, sequence numbers or receiver stop latch; sends do not prove connection or stopping.

## Last task and next step
Last code task: v0.4.2 onboarding/calibration UI. Current task: connect Tapo C207 local video to DeckDrive; user reports initial Tapo setup complete.
Next: create the local camera account, verify the local stream, then implement app playback. RTSP, offline operation and DeckDrive playback remain unverified. Deck UX and firmware checks remain pending.

## Planned, not implemented
- Safe Git updater: one-time ZIP migration, preserve profiles, refuse conflicting edits.
- Component cards: existing Drivetrain editor, Camera, independent Motor and Servo; icons/subtle animation. New channels/C5 require compatible tested firmware.
- Hold/toggle/button/trigger actions, multiple actions and conflict handling; constrained scripts later. Trackpads deferred; gyro/rear buttons need investigation; rumble optional.
- Camera active: Tapo C207 received and initial setup reported complete; local streaming/app integration next, offline network tests pending; Raspberry Pi deferred.
- Portable templates/import-export first; Steam/Workshop uncertain; ROG Ally unverified.

## Navigation and working agreement
See `deckdrive/{app,core,presentation,inputs,transport,input_map,hardware,wiring_ui,presets,camera}.py`, `tests/`, `README.md`, `VALIDATION.md`, `AGENTS.md` and `docs/` for detail.
Keep explanations concise, milestones focused and safety intact; prefer mockups before major redesigns. Obsidian/shared-chat integration is not configured; Mote is connected. Repo Markdown is authoritative; use separate branches for concurrent work.
After changes, decisions or completed tasks: keep PROJECT.md under one page, commit with a short message, report its hash and a one-line update. Read affected Mote entries first and write using their current versions: current, status, plans, ideas, ui, and roadmap when decisions change. Update only changed entries. Exclude credentials, Wi-Fi details and private login information; label hardware uncertainty. If GitHub commit fails, say so and provide the updated text.
