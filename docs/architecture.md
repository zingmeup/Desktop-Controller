# Architecture

Desktop Controller is structured around **SOLID** principles so hardware I/O, input math, mapping rules, macOS event dispatch, persistence, and Cocoa UI remain decoupled and independently testable.

## Data Flow

```mermaid
flowchart LR
    HID["hid_pro_controller.py\n(HID 0x30 Parser & Rumble)"] --> APP["app.py\n(Runloop Coordinator)"]
    APP --> GYRO["gyro_mouse.py\n(Bias, Deadzone, EMA, Accel)"]
    APP --> MAP["mapper.py\n(4-Layer & Chord Resolver)"]
    MAP --> BIND["bindings.py\n(Profiles, Presets, Shortcuts)"]
    APP --> MAC["macos_input.py\n(CGEvent Dispatch)"]
    APP --> ORB["orb.py\n(Liquid Glass Radial Orb)"]
    APP --> BAR["menubar.py\n(NSStatusBar Icon & Menu)"]
    APP --> WIN["settings_window.py\n(Sidebar Coordinator)"]
    WIN --> PANELS["panels/\n(Controller, Mapping, Pointer, Quick)"]
    WIN --> CFG["config_store.py\n(JSON Persistence & Export)"]
```

## Module Responsibilities

| Module | Responsibility |
| :--- | :--- |
| `types.py` | Core immutable data types (`Button`, `ActionType`, `StickMode`, `ShortcutSpec`, `InputAction`, `ControllerPacket`, `AppConfig`). |
| `hid_pro_controller.py` | Switch Pro Controller HID `0x30` initialization, packet parsing (buttons, calibrated sticks, 6-axis IMU), and HD rumble pulses. |
| `gyro_mouse.py` | Startup zero-bias gyro calibration, deadzone filtering, EMA smoothing, and adaptive flick acceleration. |
| `bindings.py` | `MappingProfile`, `Layer`, trigger types (`ButtonTrigger`, `StickZoneTrigger`), D-Pad presets, action groups, and built-in profiles. |
| `mapper.py` | Stateless-per-packet / stateful-clutch mapping engine resolving chords, modifier layers, stick modes, and duplicate conflict detection. |
| `macos_input.py` | Quartz `CGEvent` cursor movement, scrolling, mouse clicks (including modifier+click), keyboard shortcuts, media/brightness keys, and Dictation hotkey lookup. |
| `config_store.py` | JSON serialization/deserialization of `AppConfig`, per-profile overrides, custom profiles, Orb slices, and full bundle import/export. |
| `orb.py` | Native macOS Liquid Glass radial Orb (`NSGlassEffectView` / `NSVisualEffectView` fallback) with dynamic 2–12 slice layout. |
| `menubar.py` | `NSStatusBar` controller icon (`gamecontroller.fill` when active, `gamecontroller` when inactive) and quick-toggle dropdown menu. |
| `ui_widgets.py` | Reusable Cocoa popovers & controllers (`IconGridPopover`, `ShortcutRecorderController` with key + mouse click capture popover, `ControllerMapPopover`). |
| `panels/` | Modular Settings UI panels (`controller_panel.py`, `pointer_panel.py`, `ui_helpers.py`) composed by `settings_window.py`. |
| `app.py` | Main application coordinator connecting the HID reader, mapper, gyro, Orb, menu bar, and Settings window. |
