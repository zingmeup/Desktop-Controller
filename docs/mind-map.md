# Desktop Controller — Mental Map

> Related: [[keybindings]] · [[specification]] · [[../README|README]]

## The 3-Rule Mental Model

1. **Right Hand** = **Act on what's on screen** *(Point, Click, Confirm, Dictate, Recenter, Text Arrows)*
2. **Left Hand** = **Move around macOS** *(Scroll, Spaces, Play/Pause)*
3. **Two Left Shoulders** = **Two Lenses**
   * **`L` (Bumper)** = **App & Precision Lens** *(cursor stays active at `0.35×`, Tabs, Pages, Interactive App Switcher, Quick Key Orb)*
   * **`ZL` (Trigger)** = **Hardware & Media Lens** *(cursor freezes, Volume/Tracks, Brightness, Zoom, Back/Forward, Cycle Windows)*

---

## Visual Mind Map

```mermaid
flowchart LR
    C["Switch Pro Controller"] --> R["Right Hand (Act)"]
    C --> L["Left Hand (Navigate)"]
    C --> M["Center Row (Meta)"]
    C --> SL["Hold L (App Lens)"]
    C --> SZ["Hold ZL (Media & System Lens)"]

    R --> R1["Right Stick + Gyro: Pointer"]
    R --> R2["ZR: Left Click · R: Right Click"]
    R --> R3["R + Right Stick: Text Arrows"]
    R --> R4["R3: Recenter · Y: Dictation"]
    R --> R5["A: Enter · B: Esc · X: Spotlight"]

    L --> L1["Left Stick: Smooth 2D Scroll"]
    L --> L2["L3: Play / Pause"]
    L --> L3["D-Pad L/R: Desktop Spaces"]
    L --> L4["D-Pad U/D: Mission Control / App Windows"]

    M --> M1["- (View): Next Screen"]
    M --> M2["Home: Pause / Resume"]
    M --> M3["+ (Menu): Quick Action Orb"]
    M --> M4["L3 + R3: Recalibrate Gyro"]

    SL --> SL1["Gyro/Stick: 0.35x Precision"]
    SL --> SL2["Hold L + X: Interactive App Switcher"]
    SL --> SL3["L + +: Quick Key Orb (12)"]
    SL --> SL4["D-Pad: Prev/Next Tab · Page U/D"]
    SL --> SL5["A / B: New Tab / Close Tab"]

    SZ --> SZ1["Cursor & Gyro: Frozen"]
    SZ --> SZ2["Left Stick: Volume & Prev/Next Track"]
    SZ --> SZ3["Right Stick: Brightness High / Low"]
    SZ --> SZ4["D-Pad: Back/Fwd · Zoom In/Out"]
    SZ --> SZ5["X: Cycle App Windows"]
```

---

## Day-to-Day Workflows

* **Browsing & Reading:** `Left Stick` scrolls, `Right Stick` + `Gyro` points, `ZR` clicks, `L + D-Pad L/R` switches tabs, `ZL + D-Pad U/D` zooms in/out.
* **Dictating & Editing Text:** Tap `Y` to toggle **Voice Dictation**, hold `R` + tilt `Right Stick` to step character-by-character (`↑ ↓ ← →`), tap `L + +` for the **Quick Key Orb** (`Backspace`, `Del Word`, `Shift+Return`, `Copy`, `Paste`, `Undo`), tap `A` to send.
* **Switching Apps & Screens:** Hold `L` and tap `X` to browse open apps (`release L` to switch), tap `ZL + X` to cycle windows of the same app, tap `-` to jump between monitors, tap `R3` to recenter.
* **Media & Display:** Hold `ZL` (freezes cursor), flick `Left Stick` for Volume / Tracks or `Right Stick` for Brightness.
