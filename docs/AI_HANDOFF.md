# Give an AI assistant a useful DeckDrive task

Read root [PROJECT.md](../PROJECT.md) for the current concise status and next step. Keep it and affected Mote project entries synchronized after changes, decisions and completed tasks; use current Mote versions and report the GitHub commit hash.

Attach the repository or grant the assistant access to your fork. Supply your working sender and receiver code as well. A public repository link alone will not grant access to a private repository.

Copy and fill in this request for ChatGPT, Claude or another coding assistant:

> Adapt my DeckDrive fork for this setup. Read AGENTS.md, README.md and docs/CUSTOMIZING.md first.
>
> Robot purpose: [rover, surface vessel, etc.]
> Computer / OS / Python: [...]
> Controller and observed axis/button indices: [...]
> Actuators: [count, model, function, forward/reverse/position, known safe limits]
> Controller board and receiver firmware: [...]
> Exact working command format and transport: [...]
> Neutral and onboard loss-of-command behavior: [...]
> Camera / telemetry if needed: [...]
> Requested UI and control changes: [...]
>
> Preserve an explicit legacy two-channel option. Do not guess missing wiring, neutral settings or protocols. Keep startup disarmed, networking opt-in, hold-to-run calibration, fresh input validation, immediate neutral on stop/exit, and the onboard watchdog contract. Separate new hardware adapters from UI logic. Provide tests, setup instructions and an honest list of checks still needed on my hardware. Do not send test commands to physical motors or publish my repo automatically.

For a small change, name the exact behavior: for example, “Create a camera-rover profile using axes 1 and 4, labels Port wheel and Starboard wheel, and a maximum of 0.25. Preserve my current profile.” Calibration values depend on the hardware and should be measured rather than invented by an assistant.
