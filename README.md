# Desktop Controller

Operate your Mac with a **game controller** over Bluetooth or USB—combining Right Stick & 6-axis gyroscope pointing, 2D scrolling, a 4-layer customizable mapping engine, built-in macOS voice dictation, a native **Liquid Glass Quick-Action & Quick-Key Orb**, and a native **macOS Settings** app.

Runs in the macOS **Menu Bar** with a clean controller status icon (filled when active, outline when paused or disconnected).

---

## Features

- **4-Layer Mapping Engine (`Base`, `ZL`, `ZR`, `ZL + ZR`):** Hold triggers to switch layers cleanly, plus built-in **Modifier-First** (`ZL = ⌘`, `L = ⌃`) and custom user profiles with **JSON Import / Export**.
- **Dual Pointer (Right Stick + Gyroscope):** Thumb pointing with the Right Stick plus fine air-mouse aiming with the 6-axis gyroscope (zero-bias calibration, deadzone, EMA smoothing, flick acceleration, and `ZL + ZR` precision mode).
- **Liquid Glass Quick-Action & Quick-Key Orbs (`+`):** Translucent radial menu (`NSGlassEffectView` on macOS 26+) with **2–12 customizable slices**, SF Symbol icons, tint presets, app launching, and custom shortcuts. Use **Right Stick** to choose a slice, **Left Stick** left/right to switch between Orbs, **`A`** to trigger, and **`B` / `L3`** to close.
- **Native Keystroke & Mouse Click Recorder:** Capture any keyboard shortcut (including system hotkeys via `CGEventTap`) or modifier + mouse click (`Left`, `Right`, `Middle`) in a dedicated capture popover.
- **Native macOS Settings App:** 4-section Sidebar UI (**Controller**, **Button Mapping**, **Pointer & Feel**, **Quick Action**) with instant auto-save at `~/.config/desktop-controller/config.json`.

---

## Quick Start

```bash
uv sync
uv run desktop-controller
```

### CLI Options

| Flag | Description |
| :--- | :--- |
| `--settings` | Open the native Settings window on launch |
| `--headless` | Run without a Menu Bar icon or GUI windows |
| `--sensitivity <N>` | Override gyro cursor sensitivity |
| `--flip-x` | Invert horizontal gyro axis |
| `--no-flip-y` | Disable default vertical gyro inversion |
| `--no-rumble` | Disable tactile rumble feedback |
| `--debug` | Print live raw HID button bytes, layer state, and actions |
| `--sniff` | Sniff raw HID byte diffs from the connected controller |

> **macOS Permissions:** Grant **Accessibility** access (`System Settings → Privacy & Security → Accessibility`) when prompted so `CGEvent` can move the cursor, click, and dispatch shortcuts.

---

## Default 4-Layer Mapping

| Input | `Base` | `ZL` Held *(Text / Word)* | `ZR` Held *(Windows & Spaces)* | `ZL + ZR` Held *(System & Precision)* |
| :--- | :--- | :--- | :--- | :--- |
| **Left Stick** | Smooth 2D Scroll | — | — | Vol +/- (U/D) · Prev/Next Track (L/R) |
| **Right Stick** | Pointer *(+ Gyro)* | — | Pointer | Precision Pointer (`0.35×`) |
| **`L` / `R`** | Left Click / Right Click | — | — | — |
| **`A` / `B`** | `Return` / `Escape` | `⇧W` / — | Full Screen / Close Window | — |
| **`X` / `Y`** | Spotlight / `Backspace` | — / `⌥Backspace` | App Switcher / Minimize | — |
| **`D-Pad`** | Arrow Keys (`↑ ↓ ← →`) | `⌥Up / Down / Left / Right` | Mission Control / App Windows / Desktop L/R | — |
| **`L3` / `R3`** | — / Recenter Cursor | — | — | Play/Pause / — |
| **`L3 + R3`** | Recalibrate Gyroscope | — | — | — |
| **`+` / `-`** | Quick Action Orb / Toggle Gyro | — | — | — |
| **`Capture` / `Home`** | Voice Dictation / Pause-Resume | — | — | — |

*(All layers, stick modes, D-Pad 4-way presets, chords, and profiles can be customized in **Settings → Button Mapping**.)*

---

## Documentation

- [Architecture & SOLID Design](docs/architecture.md) — module responsibilities, data flow, and Cocoa panel separation
- [Keybindings & Profiles](docs/keybindings.md) — Default 4-Layer, Modifier-First, D-Pad presets, and Quick Orbs
- [Troubleshooting](docs/troubleshooting.md) — Accessibility permissions, Bluetooth HID `0x30`, and gyro calibration

---

## Development

```bash
uv run ruff check desktop_controller tests
uv run mypy desktop_controller
uv run pytest -v
```

## License

MIT — see [LICENSE](LICENSE).
