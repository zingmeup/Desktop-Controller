# Desktop Controller — Technical & UX Specification

## 1. Module Architecture

```text
desktop_controller/
├── types.py              # Core enums (Button, ActionType), ShortcutSpec, ControllerPacket, AppConfig
├── hid_pro_controller.py # Switch Pro HID 0x30 parser, IMU init, LEDs, rumble, non-blocking read
├── gyro_mouse.py         # Zero-bias calibration, Player-Space projection, deadzone, EMA smoothing
├── bindings.py           # Declarative MappingProfile, OrbItem, SF Symbol catalog, shortcut helpers
├── mapper.py             # Stateful button/stick state machine + anti-interference guards
├── macos_input.py        # Quartz CGEvent mouse/key/media/brightness, CoreDock, multi-display bounds
├── orb.py                # Native macOS Liquid Glass radial Orb (NSGlassEffectView / NSVisualEffectView)
├── ui_widgets.py         # SF Symbol 6x5 Grid NSPopover and NSEvent key-capture ShortcutRecorderController
├── settings_window.py    # 4-section macOS Sidebar Settings app with instant auto-save
├── config_store.py       # JSON persistence at ~/.config/desktop-controller/config.json
├── menubar.py            # NSStatusItem Menu Bar controller with template SF Symbols
└── app.py                # 120 Hz AppKit runloop host, CLI flags (--headless, --settings, --debug, --sniff)
```

---

## 2. Hardware Protocol (`ProControllerDevice`)

* **Target Device:** Nintendo Switch Pro Controller (`VendorID: 0x057E`, `ProductID: 0x2009`) via `hidapi`.
* **Initialization Subcommands:**
  * `0x03 0x30`: Enable standard full input report mode (`0x30`).
  * `0x40 0x01`: Enable 6-axis IMU (accelerometer + gyroscope).
  * `0x48 0x01`: Enable HD rumble.
  * `0x30 <mask>`: Set Player LEDs (`0x01` Live, `0x08` Paused, `0x0F` Calibrating).
* **Report `0x30` Layout:**
  * Bytes `3..5`: Digital buttons (`b_right`, `b_shared`, `b_left`).
  * Bytes `6..11`: 12-bit Left & Right analog sticks normalized to `[-1.0, 1.0]` (`+Y` up).
  * Bytes `13..48`: 3 consecutive 12-byte IMU samples (`accel_g` at `4096 LSB/g`, `gyro_dps` at `0.070 deg/s/LSB`).

---

## 3. Pointer & Anti-Interference Guarantees

* **Gyroscope (`GyroMouseEngine`):**
  * Averages the first `35` IMU samples on connect (or `L3 + R3`) to remove static bias.
  * Projects angular rate onto gravity-aligned Player Space (`accel_g` normalized) when `0.25g <= |accel| <= 2.5g`.
  * Applies radial deadzone, velocity-based acceleration, and EMA smoothing.
* **Anti-Interference Guards (`ControllerMapper`):**
  * **`ZL` Clutch Isolation:** Suppresses gyro & right-stick pointer while held, blocks `BASE` fallbacks (`ZR` press, `A`, `B`, `D-Pad U/D`), and enforces a `120 ms` post-release settle guard. (Active `ZR` drags still complete cleanly on release.)
  * **`L3 + R3` Chord Safety:** Standalone `L3` (Play/Pause) and `R3` (Recenter) fire on **button release**; pressing both together (even staggered across frames) triggers `RECALIBRATE_GYRO` once and cancels both release actions.
  * **Stick-Click Nudge Suppression:** Holding `R3` or `L3` (+ `80 ms` after release) suppresses stick movement so clicking a stick never nudges the cursor or scrolls.
  * **`R` Text Navigation vs Right Click:** Holding `R` + Right Stick emits `ARROW_UP/DOWN/LEFT/RIGHT` (at `text_nav_speed`, default `30%` Low); tapping `R` alone emits `RIGHT_CLICK` on release.
  * **Interactive App Switcher:** `Hold L + X` keeps `Cmd` held until `L` is released (`APP_SWITCHER_END`).
  * **Right Stick Priority:** Gyro deltas pause automatically while the Right Stick is actively steering outside its deadzone.

---

## 4. Settings & Persistence (`~/.config/desktop-controller/config.json`)

All changes in the Settings app apply immediately and persist to JSON:

```json
{
  "config": {
    "sensitivity": 16.0,
    "stick_pointer_speed": 14.0,
    "stick_pointer_deadzone": 0.14,
    "precision_scale": 0.35,
    "deadzone_dps": 1.4,
    "smoothing_alpha": 0.42,
    "accel_gain": 0.025,
    "flip_x": false,
    "flip_y": true,
    "stick_pointer_flip_x": false,
    "stick_pointer_flip_y": false,
    "scroll_speed": 26.0,
    "scroll_deadzone": 0.16,
    "scroll_flip_x": false,
    "scroll_flip_y": false,
    "orb_tint": "clear",
    "rumble_enabled": true
  },
  "button_overrides": {
    "ZL:X": {
      "kind": "shortcut",
      "keycode": 21,
      "modifiers": ["cmd", "shift"],
      "combo": "cmd+shift+4",
      "label": "⌘⇧4"
    }
  },
  "orb_items": [
    {
      "label": "Show Desktop",
      "icon": "macwindow.on.rectangle",
      "kind": "action",
      "action": "SHOW_DESKTOP"
    }
  ]
}
```
