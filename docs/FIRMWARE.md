# Wiring editor and firmware setup

## Standalone two-motor receiver with sequence diagnostics

`firmware/DeckDriveReceiver/DeckDriveReceiver.ino` updates the user's supplied two-motor sketch (GPIO 25/26, Wi-Fi sleep disabled). Keep the existing password locally in place of `CHANGE_ME`. This is separate from the wiring-export template, which remains unchanged.

Accepts both `left,right` and `seq,left,right`; sequence is unsigned decimal 0..4294967295. Increment once per sent packet, wrapping at uint32 maximum. The first sequence establishes a baseline. Forward gaps accumulate as estimated lost packets, including gaps spanning a motor timeout. Duplicates/older packets do not add gaps or move the sequence baseline backward; all valid packets still apply motor values and refresh the timeout exactly as before. A valid legacy packet resets sequence continuity, so send a legacy neutral packet before restarting sequence numbering. Counters are cumulative since boot.

Serial reports one line per second at 115200 baud: `seq_rx=7 lost=5 loss=41.67% legacy_rx=2`. `seq_rx` counts valid sequence-format arrivals; `legacy_rx` separately counts valid legacy arrivals. Loss percentage is `lost / (seq_rx + lost) * 100`, zero before any sequenced arrivals. This is a gap estimate: reordered packets can overestimate loss and duplicate arrivals can dilute it; no gaps before the first or after the last packet can be inferred. Legacy-only traffic has no measurable packet loss. No UDP replies, app sender changes or overlay integration are included.

Motor calculation, 50 Hz PWM, endpoints, deadzone, `delay(10)`, strict `>300 ms` timeout and 1500 µs neutral remain unchanged. The prior 500 ms PWM log is replaced by the one-second packet line. A full serial buffer skips that report instead of waiting. Host C++ execution checks parsing, gaps/wrap, invalid packets, serial backpressure and the 300/301 ms boundary; actual ESP32 compilation and hardware timing remain unverified.

Open **Robot → Add motors / edit GPIO wiring**. Add an ESC motor, name it, choose an unused GPIO and Left or Right drive. Save retains the draft in `hardware-layout.json` beside profiles. This installation-wide wiring project is separate from drive profiles. Saving does not change the board.

Up to eight physical ESC motors share two drive channels. All motors on a channel receive the same command, inversion and calibration. **Calibration moves every motor assigned to that channel.** Independent channels, individually calibrated grouped motors, position servos and C5 support require future work.

## Export and install

1. Back up your working sketch. Disconnect motor power before wiring or flashing.
2. Verify your exact classic ESP32 board pinout. GPIO selections are ESC signal connections, not motor power. Follow your ESC's grounding and power instructions. The conservative pin list excludes flash, input-only and boot-strapping pins, but cannot verify your board or wiring.
3. Choose **Export Arduino sketch**, select a destination, then open the new `.ino` in Arduino IDE.
4. Replace `CHANGE_ME` locally with your Wi-Fi password (at least eight characters). The sketch refuses network startup until changed. Do not commit credentials.
5. Install Espressif ESP32 board support and ESP32Servo, select your exact classic ESP32 board and USB port, and compile. **This template has not been compiled or hardware-tested in this delivery.**
6. Upload with motor power disconnected. Join `SteamDeck-Robot` on the Deck; keep other senders closed.
7. Verify neutral signals before powering ESCs. Secure/unload the robot, keep the physical power disconnect accessible, and follow README's hardware checklist for direction, E-stop, exit and link-loss neutral on every output.

The template preserves the supplied sketch's 50 Hz signal, 1500 microseconds neutral, 1320–1680 endpoints, 0.10 receiver deadzone, exact two-value UDP format on port 4210 and timeout after more than 300 ms without a valid packet. Invalid/partial packets do not refresh the watchdog. The app cannot detect which sketch is installed or verify actual stopping.

References: [Espressif classic ESP32 pin documentation](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html) and [ESP32Servo](https://github.com/madhephaestus/ESP32Servo). Other DevKit layouts must be checked separately. The template is adapted from the owner's supplied sketch; library licenses remain separate.
