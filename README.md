# DeckDrive — v0.4.3

A Steam Deck-first Python/PySide6 dashboard for your existing two-motor ESP32 robot. Linux and Windows launchers are included. The Drive page now includes local Tapo RTSP video; physical Steam Deck/Tapo playback is awaiting user testing.

<img src="deckdrive/assets/deckdrive-logo.png" alt="DeckDrive logo" width="128">

## What works in this version

- Independent left/right commanded-output indicators, controller diagnostics and UDP send status.
- Touch-friendly dashboard designed for a 1280 × 800 Steam Deck display.
- Maximum speed, deadzone, separate motor inversion, acceleration ramp, axis mapping and controller E-stop mapping.
- Named profiles saved atomically between sessions.
- Full four-direction calibration sequence or manual single-direction calibration, with ±0.01 adjustment and hold-to-retest.
- Battle bot drive, camera rover, twin thruster and custom two-channel starter presets.
- Editable motor role names; controller diagnostics can be hidden for a cleaner dashboard.
- Start disarmed with networking off. Explicitly enable UDP, then center sticks for 0.5 seconds and arm.
- Latched E-stop on screen, Escape, Space, or a configurable controller button (default index 1).
- Immediate neutral on E-stop, controller removal, focus loss, page changes, settings changes and normal exit. Centering a stick bypasses smoothing for that motor.
- A control-loop delay of 200 ms or more disarms on the next tick. The ESP32 handles loss of packets independently.

## Organized interface

The current build now uses the visual direction of the Robot Builder concept, with working features organized into five pages:

| Page | What you can do now |
|---|---|
| Drive | Local camera setup/video, commanded outputs, controller selection and optional diagnostics |
| Robot | Select either motor card, rename it, invert it, adjust its minimums, or open calibration |
| Controls | Inspect input and edit motor axis mappings, E-stop button, deadzone, maximum command and ramp |
| Setup | Load/save profiles, create presets, edit the robot address and enable/disable UDP |
| Calibration | Find, adjust, retest and save starting commands, individually or as a sequence |

The arm state and E-stop remain visible on every page. Changing pages disarms. **Apply changes** applies all pending fields across pages; use **Save as…** in Setup to persist them. The selected saved profile name is shown in the header.

Robot cards represent the two drive channels. The new **Add motors / edit GPIO wiring** window adds up to eight physical ESC motors, each following Left or Right drive. It saves a separate wiring project and exports a matching Arduino sketch; it does not flash or detect board wiring. Original GPIO 25/26 labels refer to the original sketch only. See [firmware setup](docs/FIRMWARE.md).

**Controls → Live input map / learn button labels** displays axes, D-pad hats and pressed buttons. Select a label, choose Learn, then release and press that physical button. Labels persist per controller identity without changing motor assignments. X and D-pad labels also identify the camera controls described below. The main diagram moves the selected vertical stick axes and highlights learned A/B/X/Y buttons; the dialog also displays learned shoulder, stick-click and rear-button labels. Availability depends on Steam Input; triggers appear as raw axes when exposed. Opening either editor disables live UDP and disarms.

Independent extra channels, position servos, C5 boards, gyro and trackpad assignments remain future work. Existing two-motor operation needs no firmware update. Deploying changed wiring requires compiling and flashing the exported sketch.

Screenshots of the actual app: [Robot](robot.png), [Controls](controls.png), [Setup](setup.png).

## Camera setup — test directly in DeckDrive

No separate VLC installation is needed. Close DeckDrive and update the app from the private repository using your existing ZIP or Git workflow. Preserve your existing `.venv` and profiles. In the app folder on the Deck, install the updated requirements and launch preview:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m deckdrive --preview
```

This installs PyAV's binary decoder alongside the existing dependencies; initial installation needs internet. PyAV/FFmpeg retain their own licenses, separate from DeckDrive's MIT license. Camera playback also works in preview; motor UDP stays unavailable there.

1. Complete initial setup in the Tapo phone app. Open **Camera settings → Advanced Settings → Camera Account** and create the separate local camera account (not your TP-Link cloud login).
2. Find the camera address in **Camera settings → Device Info**. Connect the Deck and camera to the same local network. Leave automatic addressing enabled for initial setup.
3. Leave **Setup → Camera display → Standard** selected. In **Drive → Camera setup**, enter the camera address and local account, and choose **Connect camera**.
4. Check that the image updates when you move something in view. Then test disconnect/reconnect and observe delay on the actual Deck. No physical camera or Deck has been verified by the automated tests.

The app uses Tapo RTSP over TCP on port 554. Setup offers Standard, Medium, Higher and 1080p 30 fps, detailed below; audio and recording are not included. Quality is saved in the selected profile; the address remains separate in `camera.json`. The Camera Account username and password are saved separately in `camera-username.txt` and `camera-password.txt`, outside the application folder. On Linux the password file is created with owner-only `0600` permissions before any secret is written. The directory is `$XDG_CONFIG_HOME/DeckDrive` (normally `~/.config/DeckDrive`); Windows uses `%APPDATA%/DeckDrive`. This is local plaintext storage, not encryption. Changing the address preserves the login. **Forget camera login** disconnects and deletes both login files, retaining the address and rest preset. Storage errors appear separately from ONVIF errors. Credentials are excluded from errors, logs, diagnostics and worker command lines. Nothing connects automatically at startup. Failed video connections retry after three seconds using the current session account.

Tap the camera image (or choose **Expand**) to fill the entire app content area with video. Tap the feed again to restore the normal layout. The existing armed indicator and E-stop float over the feed in a hover-highlighted bar; they remain visible without hover so Deck touch can always reach them. The existing controls and shortcuts retain their actions. Fullscreen neither switches pages nor changes armed state, UDP, motor output or controller mappings. Actual page/focus changes still disarm. Steam Deck touch behavior remains hardware-unverified.

Opening camera setup, manually connecting or disconnecting disarms and disables live motor UDP. Camera loss disarms and cancels calibration but retains already-enabled UDP, sending neutral at 20 Hz. A missing decoded frame for over one second clears the old image; each connection attempt allows up to eight seconds for its first frame. Failed attempts wait three seconds before retrying without blocking controls; status remains reconnecting until fresh video arrives. Disconnect or closing the app cancels retries and clears the active session account from memory; saved login files remain until Forget. Arming/calibration is blocked while an active camera session lacks fresh video. Recovery never arms automatically: deliberately center the sticks and re-arm. The existing stale-video threshold and all other stop paths are unchanged. Retry behavior remains hardware-unverified. A fresh decoded frame does **not** measure capture-to-display delay or certify safe remote operation.

### Measure the camera streams on the Deck

Save the camera address and local Camera Account through DeckDrive's camera setup first. Connect the Deck to the camera's network, then close DeckDrive.

In Desktop Mode, open your DeckDrive checkout in Dolphin and choose **Open Terminal Here**. Run these commands from that folder (the one containing `deckdrive` and `.venv`):

```bash
git pull --ff-only
.venv/bin/python tools/probe_camera.py
echo $?
```

Use the existing `.venv/bin/python`, not the system Python. For a ZIP installation, copy the new `tools` folder from the downloaded repository into your existing app folder and skip `git pull`.

The probe reads the saved camera address and login from the default DeckDrive config directory at runtime. It never prints them or stores them in the repository. It prints JSON for `stream1` and `stream2`: source `width`, `height`, `frame_rate`, `codec`, `bitrate_bps_estimate`, `audio_exists`, and `audio_tracks` containing each audio codec, sample rate in Hz and channel count. The video bitrate estimate is in bits per second over about five seconds of source packets per stream; it excludes network overhead. These are source measurements before the app resizes frames.

Unavailable values are `null`. A stream without audio reports `false` and an empty audio-track list. The final `echo $?` prints `0` when both probes complete, or `1` if configuration or a measurement is unavailable. Unreachable cameras exit without printing connection details. The probe does not start DeckDrive or send motor commands.

### Camera pan/tilt — unverified on hardware

Install the updated requirements, including **onvif-python 0.4.7 (MIT)**, whose license is separate from other dependencies. Camera control uses ONVIF on port 2020 and the saved local Camera Account. Authentication, capabilities and movements on the actual C207 remain unverified.

- A single exposed D-pad hat pans left/right and tilts up/down while held. If Steam Input exposes buttons instead, learn all four D-pad labels in Controls. Axis-based or ambiguous multiple-hat layouts are rejected; stick axes and safety inputs are never remapped. Learn X explicitly; no button index is guessed. Conflicts with E-stop or another camera action disable camera input.
- **Set rest** prefers a camera-native ONVIF preset when the PTZ node advertises support. It confirms the returned token using GetPresets, then saves and reads back `camera-rest.json` before reporting success. X uses GotoPreset once per press; holding X never repeats. Re-saving updates only the token previously saved for this camera/profile. If presets are unavailable, readable absolute coordinates remain a fallback, using the advertised default space when the position omits it. Cameras supporting neither method report that rest is unavailable. Old absolute presets remain readable. No ONVIF home command is used. A failed local write is never reported as a successful save.
- Release sends Stop. Camera loss/disconnect, focus/page/controller/settings changes, E-stop and close also cancel pending camera commands and request Stop. Controls require fresh video and a neutral/released input after an interruption. Camera actions do not change armed state, motor output or UDP state; existing motor safety stops still apply.
- Network work runs off the control timer with one-second request timeouts, a latest-direction slot and one pending action. Continuous moves request a one-second camera timeout and are renewed only while fresh input remains held. There is no automatic retry after a motion failure. Release controls and make a new deliberate action to try again. Stop can fail when the camera/network is unavailable; physical stopping is unverified.
- Errors retain the camera's response except authentication content, which is redacted. Long errors are scrollable and cannot push E-stop off screen. All new features remain **unverified on hardware** until tested on the Deck; a reported position change or accepted SOAP request does not remove that label.

### Camera display and link information — unverified on hardware

**Setup → Camera display** saves two preferences automatically in the selected profile: link overlay **on**, video quality **Standard** by default, including profiles created by older versions. These two display settings do not alter armed state, live UDP or motor output. Existing page/focus/profile and motor-setting stops remain unchanged.

The four choices, from lowest to highest, are:

The normal camera panel labels the actual decoded dimensions and draws the image at that size without scaling. If the panel is smaller, the centered image is cropped at the panel edges. Fullscreen still scales the complete image to fit the window and keeps the armed indicator/E-stop overlay on top. This changes presentation only, not decoder sizes, frame rates or quality selection.

| Choice | Decoded display size and update limit | RTSP source |
|---|---|---|
| Standard (default) | 1280×720, up to 30 fps | stream2 |
| Medium — unverified on hardware | 960×540, up to 20 fps | stream1 |
| Higher (unchanged; user reports Deck stalls) | 1280×720, up to 30 fps | stream1 |
| 1080p 30 fps — unverified on hardware | 1920×1080, up to 30 fps | stream1 |

Quality applies on the next camera connection attempt, including automatic reconnect; selecting it does not restart/disarm a live stream. Existing manual connection and video-loss safety stops are unchanged. Actual output dimensions and measured **display fps** appear in normal and fullscreen video, refreshed about once per second. Limits do not force the camera to supply that frame rate or measure end-to-end latency. Medium is a lower display-processing target, not verified Deck performance: all stream1 modes still decode the camera's native source before resizing. The one-second stale-frame threshold is unchanged.

The top-right overlay shows **Ping** and **Loss**. With an active camera session, overlay enabled and preview mode off, a bounded background worker issues one ICMP echo probe about once per second to the configured robot IP. Ping remains unavailable until a matching echo-reply line includes an RTT. Failed/missing/blocked ping, an unrecognized response, or an expired result returns it to unavailable. No GUI/control-timer wait, UDP packet change, firmware edit or motor-watchdog refresh is added. Turning off the overlay or disconnecting stops further probes; an in-flight probe has a 1.5-second limit. See [Windows ping](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/ping) and [Linux iputils ping](https://github.com/iputils/iputils/blob/master/doc/ping.xml).

**Loss is currently unavailable.** The ESP32 sketch reports its packet-loss counter over serial only; no confirmed serial connection or network counter endpoint exists in DeckDrive. ICMP probe loss is not substituted for that counter, and legacy app packets still have no sequence number. Displaying a real ESP32 counter requires a confirmed delivery path and sequenced drive traffic, neither of which is changed by this camera-only task. No zero or invented loss percentage is shown.

TP-Link documents the C207's physical spotlight and ONVIF video/PTZ support, but does not document an ONVIF spotlight on/off command. No physical camera capability query was possible here, so support remains **unverified**, not declared absent. No light toggle or light profile setting is added, and automatic night vision is untouched. Add a toggle only after the camera advertises an explicit spotlight command pair; an IR-lamp command is not evidence of spotlight support.

References: [ONVIF PTZ preset specification](https://www.onvif.org/specs/2512/ONVIF-PTZ-Service-Spec-v2512.pdf), [C207 product specifications](https://www.tp-link.com/us/home-networking/cloud-camera/tapo-c207/), [TP-Link RTSP/ONVIF guide](https://www.tp-link.com/us/support/faq/2680/).

Local viewing needs a Wi-Fi network, but does not require internet. Your home router is the initial test network. Using the ESP32 access point for both camera and drive traffic is a later hardware test, not a proven configuration; capacity and stability are unverified. A standalone router is another option. After changing networks the camera address may change. Setting a static IP does not create a network.

If no image appears, check the shared local network, camera address and **Camera Account** credentials. If the camera dependency is missing, rerun the installation command above. The app shows sanitized errors rather than authenticated stream URLs. See the [official Tapo local stream guide](https://www.tp-link.com/us/support/faq/2680/).

## Existing robot compatibility

The supplied working code is the protocol contract. **Existing two-motor operation requires no ESP32 firmware changes.**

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

The PySide6 error follows the incomplete dependency installation. Do not install both pygame and pygame-ce in the same virtual environment. Future updates should use this revised requirements file. See the [pygame-ce release notes](https://github.com/pygame-community/pygame-ce/releases) for supported Python versions. The dependency switch still needs verification on your Deck; Windows tests now pass with pygame-ce 2.5.9; physical Deck behavior remains a hardware check.

In preview mode:

1. Select the controller in **Drive**. Refresh if it was connected after launch.
2. Enable **Show controller diagnostics**, then move each stick and read the raw axis indices. Defaults 1 and 3 match your supplied working script. Steam Input configurations and other controllers can expose different indices.
3. In **Controls**, set the axis and E-stop button indices as needed. The raw display lists pressed button indices. Apply changes, then save a profile in **Setup**.
4. Return to Drive, release the E-stop button, center both sticks for at least half a second and click **Arm preview**. Verify the direction and output indicators. Press the controller E-stop and verify the output goes immediately to zero and stays disarmed.

If the Deck controls act as a mouse/keyboard instead of a joystick, use a Steam Input **Gamepad** layout for this app, matching how your working pygame script is launched. You can add `launch.sh` as a non-Steam application, with the extracted folder as its start directory, and select that layout. Verify it again in preview before driving. Do not run the old script alongside this app; the app's duplicate-instance protection cannot stop a different sender.

To run with live UDP available, close preview and run:

```bash
./launch.sh
```

Join **SteamDeck-Robot** in Wi-Fi settings. In Setup, click **Enable live UDP**. This starts sending neutral only. Return to Drive, select the controller, center both sticks, then click **Arm robot**. The app does not connect Wi-Fi automatically. Switching pages or losing focus disarms, so changing settings always requires arming again.

For an optional desktop shortcut, create `~/Desktop/DeckDrive.desktop` with:

```ini
[Desktop Entry]
Type=Application
Name=DeckDrive
Exec=/home/deck/Applications/deckdrive/launch.sh
Path=/home/deck/Applications/deckdrive
Icon=/home/deck/Applications/deckdrive/deckdrive/assets/deckdrive-logo.png
Terminal=false
Categories=Utility;
```

Adjust the paths if you extracted elsewhere. Mark the launcher executable/trusted using the desktop file manager. Use the terminal launcher to see errors if it does not open. Gaming Mode and suspend/resume must be checked on your Deck; they have not been hardware-tested here.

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

1. Secure the robot with wheels clear and battery disconnect accessible. Select a controller in Drive and enable live UDP in Setup. Open **Calibration**; normal driving is disarmed.
2. Choose **Full calibration** for left forward → left reverse → right forward → right reverse, or **Manual** to select just one motor/direction. Motor role names appear in the selector. Directions mean positive/negative packet commands.
3. Keep sticks centered and E-stop released. Hold **HOLD TO FIND START**. Only the selected drive channel ramps (all motors assigned to it move together), at 5 percentage points per second, up to Maximum command. Release when it starts spinning. Releasing or dragging outside commands neutral; dragging back cannot restart.
4. The **Review command** field shows the captured value. Use **− 0.01 / + 0.01**, or enter a value, to adjust it. These are packet units: 0.01 is one percentage point. Editing never runs a motor.
5. Hold **HOLD TO TEST REVIEW VALUE** to send that exact value, then release to stop. Retests stop automatically after five seconds. Adjust and repeat as needed. You must observe whether the motor starts; the app does not measure motion or certify a result.
6. Click **Use value & next direction** in full mode, or **Use this value** in manual mode. The next step starts stopped and requires a new hold. On the last full step, click **Use final value**. Full mode enables saving only after all four are accepted.
7. Click **3  Save calibration**. This disables UDP and persists accepted values. Re-enable UDP, return to Drive, center sticks and re-arm to check normal response.

Manual mode changes only the selected direction when accepted. Previous accepted changes remain staged until saved or a profile is reloaded. Switching calibration mode resets sequence progress, but does not discard already staged minimums. Reload your saved profile to discard staged changes. For an unchanged saved value, hold to retest before accepting it. You can also clear a minimum to zero on its motor card in Robot. Finding and retesting are unavailable in preview.

The existing two-decimal protocol has 1-percentage-point resolution, so a reported 17.5% threshold should be checked at the actually transmitted 17% or 18% command. Calibration records transmitted command values, not an artificial extra precision. Forward/reverse labels mean positive/negative UDP commands; motor inversion is applied before choosing the corresponding minimum in normal driving.

During a test, E-stop, controller loss, stick movement, losing focus, leaving the calibration page, network faults, or a control-loop delay stop the test. Finding stops after 20 seconds; fixed-value retests stop after five seconds. An interrupted test discards its reading and does not resume automatically. Preview cannot run a motor calibration. Your existing onboard timeout remains responsible for lost packets or a frozen app.

After calibration, moving beyond the stick deadzone jumps to that direction's starting minimum, then ramps toward the requested output. This can make starts more abrupt; it does not provide lower-speed motor control below the physical starting threshold. Centering, E-stop and reversal still pass immediately through zero. A 32% minimum with a 35% maximum leaves only a narrow forward adjustment range. Do not raise the maximum automatically to compensate.

All four minimums default to zero, so old profiles load with their previous behavior. Edit the minimum fields on the two Robot cards to adjust or clear them; values use 0–1 (for example, 0.32 = 32%). A minimum cannot exceed Maximum command. Apply and save settings after manual changes.

### Updating an existing ZIP installation

Close DeckDrive. Download a fresh ZIP from the private repository and extract it into a temporary folder. Copy its `deckdrive` package folder over the existing app's `deckdrive` package folder (replace matching files), along with `requirements.txt`, `README.md` and `tests`. Keep your existing `.venv` folder. From your existing application folder, run:

```bash
.venv/bin/python -m pip uninstall -y pygame
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m deckdrive
```

The new Calibration tab includes **Full calibration** and **Manual**, review adjustment and a separate hold-to-retest button. Existing profiles live outside the application folder and remain available. If you originally cloned with Git instead of downloading a ZIP, use `git pull --ff-only` with the app closed, then run the commands above.

## Presets and adapting DeckDrive

In **Setup**, choose a starter preset and click **Create new profile from preset**. A uniquely named saved profile is created; existing profiles remain intact. Presets preserve the connection and E-stop mapping, start with zero calibration minimums, and never raise your current maximum command. Review the axes and inversion for your controller before using them.

| Preset | Current scope |
|---|---|
| Battle bot • drive only | Independent left/right drive; no weapon controls |
| Camera rover | Two wheel/track outputs, gentler ramp; optional local Tapo video |
| Twin thruster • surface test | Port/starboard reversible outputs; no depth control or underwater Wi-Fi assumption |
| Custom two-channel | Name Motor A/B for your hardware, assign separate axes and inversion |

Use **Motor name** on each Robot card to change labels. Renaming changes presentation, not wiring or mixing. All presets use the same two-field signed command protocol. Independent additional channels, steering mixers, servos and non-center-neutral ESCs require a compatible control/transport adapter and receiver firmware; a preset alone cannot add those capabilities.

DeckDrive's code is under the [MIT license](LICENSE), allowing modification and redistribution with the license notice. The repository remains private until the owner chooses to publish it. See [customization guidance](docs/CUSTOMIZING.md) and the [ChatGPT / Claude handoff](docs/AI_HANDOFF.md) for adapting a fork. [AGENTS.md](AGENTS.md) gives coding assistants the protocol and safety requirements. Dependencies retain their own licenses.

The [logo](deckdrive/assets/deckdrive-logo.png) is used in the app header and window icon. [Brand notes](docs/BRAND.md) describe its generation. Screenshots: [dashboard](dashboard.png), [calibration](calibration.png).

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
- `presets.py`: conservative templates for the existing two signed channels.
- `camera.py`: local camera setup, live image and stale-feed handling.
- `camera_backend.py`: isolated RTSP decoder process and bounded latest-frame mailbox.

There is no background sender replaying cached throttle. The Qt timer reads input, computes and sends on one thread. If that thread stalls, packets stop and the onboard timeout takes over. Camera network/decode work runs in a separate process; the GUI reads only the latest frame without waiting for its lock. Telemetry should be a separate adapter; do not infer reception from outgoing traffic.

Dependency guidance follows the [Qt for Python virtual environment instructions](https://doc.qt.io/qtforpython-6/gettingstarted.html). Input polling follows the [pygame joystick documentation](https://www.pygame.org/docs/ref/joystick.html), including event pumping and device instance IDs. SDL background joystick events are enabled because the visible window belongs to Qt; the app independently disarms when its Qt window is inactive.

## Guided calibration layout

Calibration groups Find and Review & test into two cards. A large review value sits beside ±0.01 adjustments. Full mode shows the current direction and accepted-direction progress; Manual exposes a direction selector. The touch cue pulses only while a test runs and stops on release. It represents commanded activity, not detected motor motion. Timing, limits, release behavior and the receiver protocol are unchanged. See [full calibration](calibration-full.png).

## First-time guidance

The Drive page explains where to begin. Getting started is available from every page and explains controller selection, preview, setup and calibration; opening it disarms. Calibration explains its purpose and the find → test → save sequence in plain language. The value field has no built-in step arrows: use the separate − / + buttons or type a value.
