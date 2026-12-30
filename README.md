# DeckDrive — v0.2.1

A Steam Deck-first Python/PySide6 dashboard for your existing two-motor ESP32 robot. Linux and Windows launchers are included. Live video is a future module; the camera bay is a placeholder.

## What works in this version

- Independent left/right commanded-output indicators, controller diagnostics and UDP send status.
- Touch-friendly dashboard designed for a 1280 × 800 Steam Deck display.
- Maximum speed, deadzone, separate motor inversion, acceleration ramp, axis mapping and controller E-stop mapping.
- Named profiles saved atomically between sessions.
- Guided hold-to-test calibration with four independent starting-output thresholds.
- Start disarmed with networking off. Explicitly enable UDP, then center sticks for 0.5 seconds and arm.
- Latched E-stop on screen, Escape, Space, or a configurable controller button (default index 1).
- Immediate neutral on E-stop, controller removal, focus loss, page changes, settings changes and normal exit. Centering a stick bypasses smoothing for that motor.
- A control-loop delay of 200 ms or more disarms on the next tick. The ESP32 handles loss of packets independently.

## Existing robot compatibility

The supplied working code is the protocol contract. **No ESP32 firmware changes are required.**

| Setting | Preserved value |
|---|---|
| Wi-Fi | `SteamDeck-Robot` (join using the operating system) |
| Destination | `192.168.4.1:4210`, UDP |
| Packet | `f"{left:.2f},{right:.2f}".encode()` |
| Example | `0.50,-0.75` — no newline, headers or extra fields |
| Send cadence | 20 Hz / 50 ms while live, including neutral while disarmed |
| Default axes | `-joystick.get_axis(1)`, `-joystick.get_axis(3)` |
| Command range | −1.0 to +1.0 |
| Neutral packet | `0.00,0.00` |
| Onboard timeout | Existing `millis() - lastPacket > 300` logic |
| ESC neutral / pins | Existing 1500 µs / GPIO 25 and 26 |

The app starts with a 35% command limit, 15% deadzone and a 0.5-second ramp. These change stick response, not the wire protocol or the ESP32 PWM mapping. The deadzone is rescaled over the remaining stick travel. A full reversal goes through neutral for one tick before ramping in the opposite direction. The ESP32 may also have its own deadzone; this app does not alter it. At a low command limit the ESC may remain inside its neutral band.

**Connection status is deliberately limited:** a UDP send only means the operating system accepted the packet. Your receiver has no acknowledgement, so the dashboard cannot verify robot reception, radio loss, battery level, or actual motor motion. It never reports “robot connected” based on sending alone.

## Steam Deck setup

### Get it from your private GitHub repository

On the Steam Deck in Desktop Mode, open a browser and sign in to the same GitHub account. Open [MrBrain266/deckdrive](https://github.com/MrBrain266/deckdrive), choose **Code → Download ZIP**, and extract it. Rename the extracted `deckdrive-main` folder to `deckdrive` and move it into `/home/deck/Applications/`. This download route needs no Git credentials in Konsole.

For development with Git instead, authenticate Git on the Deck first, then clone:

```bash
mkdir -p ~/Applications
cd ~/Applications
git clone https://github.com/MrBrain266/deckdrive.git
```

The repository is private, so unauthenticated cloning will fail. A GitHub account password does not work as a Git HTTPS password; use GitHub's supported Git authentication or the signed-in ZIP download above. Once cloned, get later updates with `git pull --ff-only` from the repository folder while the app is closed. ZIP downloads do not include Git history; download a fresh ZIP for updates instead. Profiles live outside the app folder and are retained.

### Install and launch

Use Desktop Mode for the first run. Keep your original `tankdrive.py` and ESP32 sketch as backups. Extract this folder to `/home/deck/Applications/deckdrive` (or another writable folder).

While connected to the internet, open Konsole in the extracted folder and run:

```bash
cd /home/deck/Applications/deckdrive
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
chmod +x launch.sh
./launch.sh --preview
```

Use Python 3.10 or newer with wheels available for PySide6 and pygame-ce; Python 3.12 is the original tested Windows runtime. pygame-ce supplies the same `import pygame` module used by the app and provides prebuilt packages for newer Python versions. Requirements allow binary packages only, so installation cannot silently fall back to compiling pygame on SteamOS. The virtual environment lives in your home folder. Do not install into SteamOS's system Python or disable its read-only filesystem for this app. If your existing Deck Python lacks `venv` or a dependency has no compatible wheel, save the exact error and `python3 --version` for troubleshooting. Initial dependency installation needs internet; driving does not.

If an older download failed with `No such file or directory: 'gcc'` followed by `No module named 'PySide6'`, run these commands inside your extracted app folder while connected to the internet:

```bash
.venv/bin/python -m pip uninstall -y pygame
.venv/bin/python -m pip install --only-binary=:all: "PySide6>=6.8,<7" "pygame-ce>=2.5.7,<3"
.venv/bin/python -m deckdrive --preview
```

The PySide6 error follows the incomplete dependency installation. Do not install both pygame and pygame-ce in the same virtual environment. Future updates should use this revised requirements file. See the [pygame-ce release notes](https://github.com/pygame-community/pygame-ce/releases) for supported Python versions. The dependency switch still needs verification on your Deck; the earlier test results used original pygame.

In preview mode:

1. Select the controller in **Drive**. Refresh if it was connected after launch.
2. Move each stick and read the raw axis indices. Defaults 1 and 3 match your supplied working script. Steam Input configurations and other controllers can expose different indices.
3. In **Settings & profiles**, set the axis and E-stop button indices as needed. The raw display lists pressed button indices. Apply settings, then save a profile.
4. Return to Drive, release the E-stop button, center both sticks for at least half a second and click **Arm preview**. Verify the direction and output indicators. Press the controller E-stop and verify the output goes immediately to zero and stays disarmed.

If the Deck controls act as a mouse/keyboard instead of a joystick, use a Steam Input **Gamepad** layout for this app, matching how your working pygame script is launched. You can add `launch.sh` as a non-Steam application, with the extracted folder as its start directory, and select that layout. Verify it again in preview before driving. Do not run the old script alongside this app; the app's duplicate-instance protection cannot stop a different sender.

To run with live UDP available, close preview and run:

```bash
./launch.sh
```

Join **SteamDeck-Robot** in Wi-Fi settings. In Settings, click **Enable live UDP**. This starts sending neutral only. Return to Drive, select the controller, center both sticks, then click **Arm robot**. The app does not connect Wi-Fi automatically. Switching pages or losing focus disarms, so changing settings always requires arming again.

For an optional desktop shortcut, create `~/Desktop/DeckDrive.desktop` with:

```ini
[Desktop Entry]
Type=Application
Name=DeckDrive
Exec=/home/deck/Applications/deckdrive/launch.sh
Path=/home/deck/Applications/deckdrive
Icon=input-gaming
Terminal=false
Categories=Utility;
```

Adjust both paths if you extracted elsewhere. Mark the launcher executable/trusted using the desktop file manager. Use the terminal launcher to see errors if it does not open. Gaming Mode and suspend/resume must be checked on your Deck; they have not been hardware-tested here.

## Windows setup

With a compatible Python installed, open a terminal in this folder:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m deckdrive --preview
```

Use `launch.bat` for subsequent launches. Windows needs a connected gamepad and the correct axis/button mapping. Ordinary Linux desktops use the same virtual environment commands as the Deck.

## Safety and first hardware check

The E-stop here is a **software stop command**, not a physical power disconnect. Use your accessible battery disconnect and existing onboard failsafe. UDP can drop or reorder packets; there are no sequence numbers or receiver-side E-stop latch in the preserved protocol. A delayed old packet can therefore briefly reassert a command. This milestone does not add weapon control or certify a competition-ready safety system.

Your supplied ESP32 loop sets both speeds to zero after **more than** 300 ms without a valid packet, then calls `motorPWM` and writes both ESC outputs. Keep that code and verify `motorPWM(0)` returns 1500 µs. The exact hardware latency includes loop scheduling and PWM update time; it is not a hard 300.000 ms guarantee.

Before driving, secure the robot with wheels/propellers removed or the drive safely unloaded, and keep the power disconnect accessible:

1. Check preview mappings and the controller E-stop first with motor power disconnected.
2. Enable live UDP while disarmed. Confirm both channels show 1500 µs on the ESP32 before powering the ESC. Let the ESC finish its normal neutral arming sequence.
3. Test one motor at a time at low command. Verify forward/reverse, centering and E-stop.
4. Confirm closing the window and removing the controller command neutral. Confirm returning to the app never automatically arms it.
5. With the robot secured and driving a low test command, stop the sender or disconnect Wi-Fi. Verify the ESP32 commands **both** channels to 1500 µs after its timeout. Repeat for app termination/suspend. Normal exit sends three neutral packets; crash, force-kill and total link loss rely on the onboard watchdog.

Because the receiver does not acknowledge packets, brief radio interruption followed by recovery can resume commands while the app remains armed. Use E-stop before intentional network changes. A future protocol version would need receiver acknowledgements, freshness checks and an onboard arm/stop latch to change this behavior.

## Starting-output calibration

This calibrates the app's starting command, not the ESC firmware. No sensor detects movement: you watch the motor, release the button when it starts, and explicitly record that released reading. Raw axes show stick position. Calibration readings always show actual commands.

The Drive bars use a **usable-drive scale**: the saved minimum for that motor/direction is 0%, and Maximum command is 100% (−100% in reverse). The actual command remains visible underneath. With a 32% forward minimum and a 35% maximum, actual commands of 32%, 33.5% and 35% display as 0%, 50% and 100% usable drive. **0% at minimum can still spin the motor**; centered sticks explicitly display STOPPED / neutral and send zero. A minimum equal to the maximum is labelled fixed output with no adjustable range. This is a display change only; it does not alter motor commands or the configured maximum.

1. Secure the robot with wheels off the ground and the battery disconnect accessible. Select the controller in Drive and enable live UDP in Settings. Open **Calibration**; normal driving is disarmed.
2. Select **Left • forward (+)**. Keep both sticks centered and the controller E-stop released. Hold **HOLD TO TEST** using touch or the mouse.
3. Output rises from zero at 5 percentage points per second on that motor only. The ceiling is your current Maximum command (35% by default); it is never increased automatically. Release immediately when the motor starts. Release sends neutral. Dragging off the button also stops; dragging back does not restart it.
4. Click **Record released reading — motor started here** only if the motor just started. Repeat for left reverse, right forward and right reverse. Readings are staged until you save them.
5. Click **Apply and save thresholds to selected profile**. This disables UDP and saves the four values. Re-enable UDP in Settings, then return to Drive and re-arm to test normal stick response.

The existing two-decimal protocol has 1-percentage-point resolution, so a reported 17.5% threshold should be checked at the actually transmitted 17% or 18% command. Calibration records transmitted command values, not an artificial extra precision. Forward/reverse labels mean positive/negative UDP commands; motor inversion is applied before choosing the corresponding minimum in normal driving.

During a test, E-stop, controller loss, stick movement, losing focus, leaving the calibration page, network faults, or a control-loop delay stop the test. Tests also stop after 20 seconds. An interrupted test discards its reading and does not resume automatically. Preview cannot run a motor calibration. Your existing onboard timeout remains responsible for lost packets or a frozen app.

After calibration, moving beyond the stick deadzone jumps to that direction's starting minimum, then ramps toward the requested output. This can make starts more abrupt; it does not provide lower-speed motor control below the physical starting threshold. Centering, E-stop and reversal still pass immediately through zero. A 32% minimum with a 35% maximum leaves only a narrow forward adjustment range. Do not raise the maximum automatically to compensate.

All four minimums default to zero, so old profiles load with their previous behavior. Edit the four minimum fields in Settings to adjust or clear them; values use 0–1 (for example, 0.32 = 32%). A minimum cannot exceed Maximum command. Apply and save settings after manual changes.

### Updating an existing ZIP installation

Close DeckDrive. Download a fresh ZIP from the private repository and extract it into a temporary folder. Copy its `deckdrive` package folder over the existing app's `deckdrive` package folder (replace matching files), along with `requirements.txt`, `README.md` and `tests`. Keep your existing `.venv` folder. From your existing application folder, run:

```bash
.venv/bin/python -m pip uninstall -y pygame
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m deckdrive
```

The new window has a **Calibration** tab. Existing profiles live outside the application folder and remain available. If you originally cloned with Git instead of downloading a ZIP, use `git pull --ff-only` with the app closed, then run the commands above.

## Profile storage

- Linux / Deck: `${XDG_CONFIG_HOME:-~/.config}/DeckDrive/profiles.json`
- Windows: `%APPDATA%\DeckDrive\profiles.json`
- Override for testing: `python -m deckdrive --profiles /path/to/profiles.json`

**Apply** changes the active settings and disarms. **Save as…** persists them under a chosen name, replacing that name if it exists. **Load profile** switches settings and remembers the selection. Arming and live-network state are never saved. An invalid profile file loads safe defaults with a warning; the next explicit save preserves the unreadable file under a timestamped backup name.

## Development and verification

```bash
.venv/bin/python -m unittest discover -s tests -v
QT_QPA_PLATFORM=offscreen .venv/bin/python -m deckdrive --smoke-test
```

For Windows, use `.venv\Scripts\python.exe`; set `$env:QT_QPA_PLATFORM='offscreen'` before the smoke test. `--smoke-test` forces preview, opens the dashboard and exits automatically. See `VALIDATION.md` for actual results and remaining hardware checks.

Modules:

- `core.py`: input shaping, latched control state, validation and profile storage.
- `inputs.py`: pygame device selection, polling and disconnect handling.
- `transport.py`: exact legacy packet format, nonblocking UDP and neutral-on-close.
- `app.py`: dashboard, settings, 20 Hz control timer and lifecycle handling.
- `camera.py`: replaceable camera pane; no video capture yet.

There is no background sender replaying cached throttle. The Qt timer reads input, computes and sends on one thread. If that thread stalls, packets stop and the onboard timeout takes over. Future camera decode/network work must run separately, hand off only the latest frame to the UI, and never block this control loop. Telemetry should be a separate adapter; do not infer reception from outgoing traffic.

Dependency guidance follows the [Qt for Python virtual environment instructions](https://doc.qt.io/qtforpython-6/gettingstarted.html). Input polling follows the [pygame joystick documentation](https://www.pygame.org/docs/ref/joystick.html), including event pumping and device instance IDs. SDL background joystick events are enabled because the visible window belongs to Qt; the app independently disarms when its Qt window is inactive.
