# Wiring editor and firmware setup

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
