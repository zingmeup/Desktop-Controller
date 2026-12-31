<p align="center">
  <img src="assets/banner-hero.png" alt="Desktop Controller — Operate macOS with a game controller" width="100%" />
</p>

<h1 align="center">Desktop Controller</h1>

<p align="center">
  <strong>Control macOS from your couch or desk using a game controller—with 6-axis gyro aiming, 4-layer shortcuts, and a native Liquid Glass Orb.</strong>
</p>

<p align="center">
  <a href="https://github.com/zingmeup/Desktop-Controller/actions/workflows/ci.yml">
    <img src="https://github.com/zingmeup/Desktop-Controller/actions/workflows/ci.yml/badge.svg" alt="CI" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" />
  </a>
  <img src="https://img.shields.io/badge/macOS-14%2B%20(Liquid%20Glass%2026%2B)-black.svg" alt="macOS 14+" />
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB.svg" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Version-0.1.0-teal.svg" alt="Version 0.1.0" />
</p>

---

## Why Desktop Controller?

Standard macOS gamepad support only works inside games. **Desktop Controller** turns your controller into a full macOS input device—combining thumbstick & gyroscope pointing, smooth 2D scrolling, chorded editing shortcuts, macOS Voice Dictation, and a translucent radial launcher in a lightweight Menu Bar app.

---

## Features at a Glance

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="assets/feature-layers.png" alt="4-Layer Mapping Engine" width="100%" />
      <br />
      <strong>4-Layer Mapping Engine</strong>
      <br />
      Hold <code>ZL</code>, <code>ZR</code>, or <code>ZL + ZR</code> to switch cleanly between <strong>Base</strong>, <strong>Text/Edit</strong>, <strong>Clipboard</strong>, and <strong>System/Spaces</strong> layers—plus a built-in <strong>Modifier-First</strong> (<code>ZL = ⌘</code>, <code>L = ⌃</code>) profile and full JSON Import/Export.
    </td>
    <td width="50%" valign="top">
      <img src="assets/feature-orb.png" alt="Liquid Glass Quick-Action & Quick-Key Orb" width="100%" />
      <br />
      <strong>Liquid Glass Quick-Action &amp; Quick-Key Orbs</strong>
      <br />
      Press <code>+</code> to summon a native frosted radial menu (<code>NSGlassEffectView</code> on macOS 26+) with <strong>2–12 customizable slices</strong>. Use <strong>Right Stick</strong> to pick a slice, <strong>Left Stick</strong> left/right to switch between Quick Action &amp; Quick Key, and <code>A</code> to run.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="assets/feature-pointer.png" alt="Dual Pointer: Right Stick + 6-Axis Gyroscope" width="100%" />
      <br />
      <strong>Dual Pointer (Right Stick + 6-Axis Gyro)</strong>
      <br />
      Relaxed thumb pointing with the Right Stick paired with fine air-mouse aiming from the gyroscope—featuring automatic zero-bias calibration, deadzone, EMA smoothing, flick acceleration, and <code>0.35×</code> precision mode.
    </td>
    <td width="50%" valign="top">
      <img src="assets/feature-recorder.png" alt="Native Settings App & Keystroke/Click Recorder" width="100%" />
      <br />
      <strong>Native Settings &amp; Keystroke / Click Recorder</strong>
      <br />
      Configure every button, stick mode, D-Pad 4-way preset, and Orb slice in a 4-section macOS Sidebar app. Record any keyboard shortcut (even system hotkeys) or modifier + mouse click (<code>⌘Click</code>, <code>Right Click</code>, <code>Middle Click</code>) in the capture popover.
    </td>
  </tr>
</table>

---

## How to Use

### 1. Install & Launch

```bash
uv sync
uv run desktop-controller
```

### 2. Grant Accessibility Access

On first launch, allow **Accessibility** access in **System Settings → Privacy & Security → Accessibility** (or click **Grant Access…** in **Settings → Controller**) so `CGEvent` can move the cursor, click, and dispatch shortcuts.

### 3. Connect & Control

Pair your controller over Bluetooth or USB. The Menu Bar icon shows a **filled controller** when active and an **outline controller** when paused or searching.

| Quick Action | Input |
| :--- | :--- |
| **Open / Close Quick Orb** | Press **`+`** (or **`B` / `L3`** to dismiss) |
| **Choose Orb Slice / Switch Orbs** | **Right Stick** to choose slice · **Left Stick** L/R to switch Orb |
| **Recalibrate Gyroscope** | Press **`L3 + R3`** |
| **Recenter Cursor** | Press **`R3`** |
| **Pause / Resume Controller** | Press **`Home`** |
| **Open Settings Window** | Click Menu Bar icon → **Settings…** (or run with `--settings`) |

### CLI Options

| Flag | Description |
| :--- | :--- |
| `--settings` | Open the native Settings window on launch |
| `--headless` | Run without a Menu Bar icon or GUI windows |
| `--sensitivity <N>` | Override gyro cursor sensitivity |
| `--flip-x` / `--no-flip-y` | Invert horizontal gyro axis or disable vertical inversion |
| `--no-rumble` | Disable tactile rumble feedback |
| `--debug` | Print live HID button state, active layer, and dispatched actions |
| `--sniff` | Inspect raw HID byte diffs from the connected controller |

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

*(Every layer, stick role, D-Pad 4-way preset, chord, and profile is customizable in **Settings → Button Mapping**.)*

---

## Privacy & Local-First

- **100% local:** Zero network requests, telemetry, or cloud dependencies.
- **Local persistence:** Settings, custom profiles, and Orb slices are saved to `~/.config/desktop-controller/config.json`.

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
